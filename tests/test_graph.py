"""test import graph"""
# pylint: disable=missing-function-docstring

# imports
import xml.etree.ElementTree as ET

import pytest

# local imports
from phy_imports_resolver.resolver import ImportResolver
from tests._common import SRC_DIR, TEST_OUTPUT_DIR


@pytest.mark.skip()
def test_print_graphml():
    entry_file = SRC_DIR / 'phy_imports_resolver' / 'resolver.py'
    resolver = ImportResolver(project_dir=SRC_DIR)
    result = resolver.start(entry_file)

    with open(TEST_OUTPUT_DIR / f'{entry_file.stem}.xml', 'w+', encoding='utf8') as _f:
        graph_ml = result.graph_ml()
        ET.indent(graph_ml, space=' ' * 2, level=0)
        _f.write(ET.tostring(graph_ml, encoding='unicode', method='xml'))
