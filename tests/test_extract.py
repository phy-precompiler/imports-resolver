""" test extract import ast nodes """
# pylint: disable=missing-function-docstring

# imports
import pytest

# local imports
from phy_imports_resolver._extractor import extract_import_ast_nodes

# constants
from tests._common import TEST_DIR


@pytest.mark.skip()
def test_extract_import_ast_nodes():
    # test_py_file = SRC_DIR / 'phy_imports_resolver' / 'resolver.py'
    test_py_file = TEST_DIR / 'nontest_demo_code.py'

    for import_ast in extract_import_ast_nodes(test_py_file):
        print(import_ast)
