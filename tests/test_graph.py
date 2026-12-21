"""test import graph"""
# pylint: disable=missing-function-docstring

# imports
import xml.etree.ElementTree as ET

import networkx as nx
import pytest

# local imports
from phy_imports_resolver.resolver import ImportResolver
from tests._common import SRC_DIR, TEST_OUTPUT_DIR, TMP_DIR


@pytest.mark.skip()
def test_print_graphml():
    entry_file = SRC_DIR / 'phy_imports_resolver' / '_extractor.py'
    resolver = ImportResolver(project_dir=SRC_DIR)
    result = resolver.start(entry_file)

    with open(TEST_OUTPUT_DIR / f'{entry_file.stem}.xml', 'w+', encoding='utf8') as _f:
        graph_ml = result.graph_ml()
        ET.indent(graph_ml, space=' ' * 2, level=0)
        _f.write(ET.tostring(graph_ml, encoding='unicode', method='xml'))


@pytest.mark.skip()
def test_draw_graphviz():
    """draw graph with graphviz"""
    lib_name = 'phy_imports_resolver'
    project_dir = TMP_DIR / lib_name
    entire_file = project_dir / lib_name / '__init__.py'
    resolver = ImportResolver(project_dir=project_dir, search_for_suffixes=('.py',))

    try:
        result = resolver.start(entire_file)
        graph_ml = result.graph_ml(ignore_pruned=False)
        ET.indent(graph_ml, space=' ' * 2, level=0)

        nx_graph = nx.parse_graphml(
            ET.tostring(graph_ml, encoding='unicode', method='xml')
        )

    except RecursionError:
        print('Resolved mod: ', resolver.resolved_mods)

    # export as svg with graphviz
    dot = nx.nx_pydot.to_pydot(nx_graph)
    dot.set_rankdir('LR')
    dot.set_node_defaults(shape='box', style='rounded')

    dot.write_svg(TEST_OUTPUT_DIR / f'{lib_name}.svg')
