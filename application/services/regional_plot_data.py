"""Reproducible display summaries from saved joint histories, without refitting."""
from collections import defaultdict
import math


PROCESS_NAMES = ('in_situ', 'immigration', 'emigration')
RATE_NAMES = ('in_situ_per_lineage_ma', 'immigration_per_resident_ma', 'emigration_per_source_lineage_ma')
VIEW_COLUMNS = ('group', 'region', 'younger_ma', 'older_ma', 'metric', 'median', 'low', 'high',
                'available', 'total', 'low_support')


def percentile(values, p):
    position = (len(values)-1)*p
    lower = int(position)
    return values[lower] + (values[min(lower+1, len(values)-1)]-values[lower])*(position-lower)


class RegionalPlotData:
    def __init__(self, result):
        self.total = result['config']['replicates']
        self.histories = defaultdict(list)
        for row in result['joint_rows']:
            self.histories[(row['group'], row['region'], row['replicate'])].append(row)
        for rows in self.histories.values():
            rows.sort(key=lambda r: -r['older_ma'])
        self.cache = {}

    def summarize(self, group, metrics, smoothing=1, band=90, min_available=80):
        if smoothing not in (1, 2, 5, 10) or band not in (50, 90) or not 0 <= min_available <= 100:
            raise ValueError('Invalid regional display settings.')
        key = (group, tuple(metrics), smoothing, band, min_available)
        if key in self.cache:
            return self.cache[key]
        cells = defaultdict(list)
        for (selected_group, region, replicate), rows in self.histories.items():
            if selected_group != group:
                continue
            for i, row in enumerate(rows):
                for metric in metrics:
                    # Cumulative totals and stored ratios are never averaged over time.
                    window = smoothing if metric in PROCESS_NAMES + RATE_NAMES else 1
                    values = rows[max(0, i-window+1):i+1]
                    value = None
                    if len(values) == window:
                        if metric in RATE_NAMES:
                            numerator = PROCESS_NAMES[RATE_NAMES.index(metric)]
                            exposure = math.fsum(v['residents_start']*(v['older_ma']-v['younger_ma']) for v in values)
                            unresolved = numerator == 'emigration' and any(v['unresolved'] > 0 for v in values)
                            if exposure > 0 and not unresolved:
                                value = math.fsum(v[numerator] for v in values)/exposure
                        elif metric in PROCESS_NAMES:
                            value = math.fsum(v[metric] for v in values)/window
                        else:
                            value = row[metric]
                    cells[(region, row['younger_ma'], row['older_ma'], metric)].append(value)
        output = []
        tail = (1-band/100.)/2
        for (region, young, old, metric), samples in sorted(cells.items()):
            if len(samples) != self.total:
                raise ValueError('Joint-history display has an incomplete replicate grid.')
            usable = sorted(v for v in samples if v is not None)
            output.append(dict(group=group, region=region, younger_ma=young, older_ma=old, metric=metric,
                median=percentile(usable, .5) if usable else None,
                low=percentile(usable, tail) if usable else None,
                high=percentile(usable, 1-tail) if usable else None,
                available=len(usable), total=self.total,
                low_support=len(usable)*100 < min_available*self.total))
        self.cache[key] = output
        return output

    @staticmethod
    def coordinate(row):
        metric = row['metric']
        if metric.startswith('cumulative_') or metric in ('residents_end', 'in_situ_fraction'):
            return row['younger_ma']
        if metric == 'residents_start':
            return row['older_ma']
        return (row['younger_ma']+row['older_ma'])/2

    @staticmethod
    def crop(rows, oldest):
        return [r for r in rows if 0 <= RegionalPlotData.coordinate(r) <= oldest]
