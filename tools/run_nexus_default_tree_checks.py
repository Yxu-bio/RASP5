"""Regression checks for the NEXUS default-tree marker used by ape exports."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from infrastructure.tree.tree_reader import TreeReader


def main():
    reader = TreeReader()
    for marker in ('', '* ', '*'):
        text = '#NEXUS\nBEGIN TREES;\n TREE %sUNTITLED = [&R] (1:0.123456789,2:0.123456789);\nEND;\n' % marker
        assert reader._parse_all_tree_blocks(text) == [('UNTITLED', '(1:0.123456789,2:0.123456789);')]
    text = '#NEXUS\nBEGIN TREES;\nTREE * first = (a:1,b:1);\ntree second = (a:2,b:2);\nEND;'
    assert reader._parse_all_tree_blocks(text) == [('first', '(a:1,b:1);'), ('second', '(a:2,b:2);')]
    annotated = '(1[&range={1,2},other=(1,2)]:0.123456789,2:0.123456789);'
    assert reader._replace_numeric_taxa(annotated, {'1': 'Alpha', '2': 'Beta'}) == \
        '(Alpha[&range={1,2},other=(1,2)]:0.123456789,Beta:0.123456789);'
    print('PASS: default marker, multiple trees, annotated numeric tips, annotation/branch precision preserved')


if __name__ == '__main__':
    main()
