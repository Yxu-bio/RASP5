"""Scientific identities for regional outputs; never infer a rate from a count."""

QUANTITIES = {
    'in_situ': ('Local lineage gain', 'assembly'),
    'immigration': ('Immigration', 'assembly'),
    'emigration': ('Known outgoing contribution', 'assembly'),
    'residents_start': ('Resident lineages at bin start', 'diversity'),
    'residents_end': ('Resident lineages at bin end', 'diversity'),
    'local_loss': ('Regional disappearance', 'accounting'),
    'initial_residents': ('Initial root occupancy', 'accounting'),
    'sample_termination': ('Older sampled-tip termination', 'accounting'),
    'unresolved': ('Unresolved outgoing events', 'diagnostics'),
    'in_situ_fraction': ('Local share of accumulated gains', 'composition'),
}
QUESTIONS = (
    ('diversity', 'How many sampled lineages occupied each region?'),
    ('assembly', 'How did local gains and dispersal change?'),
    ('composition', 'What share of gains arose locally?'),
    ('accounting', 'What added or removed lineages in the region?'),
    ('diagnostics', 'Which dispersal origins are unresolved?'),
)
RATE_KEYS = {
    'in_situ_per_lineage_ma': 'in_situ',
    'immigration_per_resident_ma': 'immigration',
    'emigration_per_source_lineage_ma': 'emigration',
}
SUMMARIES = {
    'count': 'Contributions per time bin', 'cumulative': 'Cumulative contributions',
    'rate': 'Contributions / starting resident / Ma',
    'stock': 'Resident lineage count', 'fraction': 'Fraction of accumulated gains',
    'interval': 'Dated-interval overlap count',
}


def metric_definition(metric, mode, smoothing_bins=None):
    if mode not in ('histories', 'dated_events'):
        raise ValueError('Unknown regional input mode: ' + str(mode))
    quantity, summary = metric, 'count'
    if metric in RATE_KEYS:
        quantity, summary = RATE_KEYS[metric], 'rate'
    elif metric.startswith('cumulative_'):
        quantity, summary = metric[len('cumulative_'):], 'cumulative'
    elif metric.startswith('interval_support_'):
        quantity, summary = metric[len('interval_support_'):], 'interval'
    elif metric in ('residents_start', 'residents_end'):
        summary = 'stock'
    elif metric == 'in_situ_fraction':
        summary = 'fraction'
    if quantity not in QUANTITIES:
        raise ValueError('Unknown regional metric: ' + metric)
    if mode == 'dated_events' and (quantity not in ('in_situ', 'immigration', 'emigration', 'unresolved') or summary in ('rate', 'stock', 'fraction')):
        raise ValueError('Dated events do not supply resident-lineage exposure: ' + metric)
    if mode == 'histories' and summary == 'interval':
        raise ValueError('Complete histories do not use dated-interval overlap: ' + metric)
    label, question = QUANTITIES[quantity]
    if mode == 'dated_events':
        label = {'in_situ': 'Recorded local diversification', 'emigration': 'Recorded outgoing events',
                 'unresolved': 'Undetermined regional direction'}.get(quantity, label)
    definitions = {
        'count': ('event contributions / bin', 'Sum of contributions within each time bin, not a fitted event-rate parameter.'),
        'cumulative': ('event contributions', 'Accumulated contributions from older to younger ages; cropping does not reset accumulation.'),
        'rate': ('contributions / resident / Ma', 'Bin contributions divided by starting regional residents times bin duration. Zero exposure is NA. This is a descriptive normalized frequency, not fitted d or e.'),
        'stock': ('sampled resident lineages', 'Reconstructed lineages occupying this region at a bin boundary; not total species richness corrected for missing or extinct taxa.'),
        'fraction': ('fraction', 'Cumulative local gain / (cumulative local gain + cumulative immigration). Zero total is NA.'),
        'interval': ('overlapping dated intervals', 'Number of event age intervals overlapping a bin. One interval can enter several bins; not event probability, event rate or total event count.'),
    }
    unit, definition = definitions[summary]
    if mode == 'dated_events':
        if summary == 'interval':
            if smoothing_bins and smoothing_bins > 1:
                definition += ' Displayed values are centered means across %d bins, not single-bin counts; incomplete windows are unavailable.' % smoothing_bins
            elif smoothing_bins is None:
                definition += ' The saved result may average these counts across a centered window.'
        else:
            definition += ' Only records with a supplied central age are counted.'
        definition += ' Regional roles are taken from event records, not inferred from a tree or allocated by route probabilities.'
    elif quantity == 'emigration':
        definition += ' Outgoing contributions do not imply regional loss. Probabilistic source routes contribute fractional weights, not additional events.'
    if mode == 'histories' and quantity == 'in_situ':
        definition += ' Local gain is the net resident-lineage increase at an eligible split, not every speciation node.'
    if mode == 'histories' and quantity == 'unresolved':
        definition += ' Undetermined sources are retained, never redistributed.'
    if quantity == 'local_loss':
        definition += ' Regional disappearance is not global extinction.'
    return dict(metric=metric, quantity=quantity, quantity_label=label, question=question,
                summary=summary, summary_label=SUMMARIES[summary], unit=unit, definition=definition)


def assembly_definition(result):
    config = result['config']
    mode = config['mode']
    metrics = list(dict.fromkeys(row['metric'] for row in result['summary']))
    return dict(format='rasp5_regional_analysis_definition_v1', source_mode=mode,
        regions=config.get('regions', {}), time_unit='Ma',
        data_object='Clade-specific complete history pools with shared regional mapping' if mode == 'histories' else 'Dated regional event catalogue',
        comparison_unit='One sampled history per clade per joint replicate' if mode == 'histories' else 'One regional role per original event',
        uncertainty='Quantiles across joint histories, conditional on supplied trees, models and pool weights' if mode == 'histories' else 'Supplied event-age intervals; no assumed within-interval density',
        metrics=[metric_definition(metric, mode, config.get('smoothing_bins')) for metric in metrics],
        followups=dict(node_randomization='Requires all eligible original nodes and node-mapped events; branch events cannot be relabeled as nodes.',
            geographic_predictors='Requires matched clade-region observations, geographic covariates and explicitly defined lineage-time exposure. Associations are not causal effects.'))
