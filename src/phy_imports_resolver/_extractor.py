"""extract import ast node from code"""

# imports
from pathlib import Path
from typing import List

# local imports
from phy_imports_resolver._phy_compat import GeneratedParser, Import, ImportFrom, NodeVisitor

# typings
ImportUnionAst = Import | ImportFrom


class _ImportAstVisitor(NodeVisitor):
    # instance attributes
    imported_ast_nodes: List[ImportUnionAst]

    def __init__(self):
        """constructor"""
        super().__init__()
        self.imported_ast_nodes = []

    def visit_Import(self, node):
        """override `visit_Import` method"""
        self.imported_ast_nodes.append(node)
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        """override `visit_ImportFrom` method"""
        self.imported_ast_nodes.append(node)
        self.generic_visit(node)


def extract_import_ast_nodes(file: Path) -> List[ImportUnionAst]:
    """extract import ast node from code"""
    parser = GeneratedParser.parse_file(file)
    ast_root = parser.start()

    visitor = _ImportAstVisitor()
    visitor.visit(ast_root)
    return visitor.imported_ast_nodes
