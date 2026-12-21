"""types to describe import relationship among modules"""

# imports
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple, Iterator

# local imports
from phy_imports_resolver._extractor import extract_import_ast_nodes, ImportUnionAst

# constants

# Search for python code file with these file suffixes by module name.
DEFAULT_SEARCH_FOR_SUFFIXES: Tuple[str, ...] = ('.py', '.pyi')


@dataclass
class Module:
    """Like builtin `module` object but in parsing time instead of runtime."""

    name: str
    path: Path

    # define `__eq__` & `__hash__` to use `set` collection of this class
    def __eq__(self, other: 'Module') -> bool:  # type: ignore[override]
        if not isinstance(other, Module):  # include subclasses
            return False
        return self.path.resolve() == other.path.resolve()

    def __hash__(self):
        return hash(str(self.path.resolve()))


@dataclass
class ModuleFile(Module):
    """module as single file, with file name the same as module name"""

    def extract_import_ast(self) -> List[ImportUnionAst]:
        """extract import ast node from module file"""
        return extract_import_ast_nodes(self.path)

    @classmethod
    def create_or_null(cls, name: str, path: Path) -> Optional['ModuleFile']:
        """validate before create instance; if failed, return None"""
        if path.exists() and path.is_file():
            return cls(name=name, path=path)
        return None

    @classmethod
    def create_or_err(cls, name: str, path: Path) -> Optional['ModuleFile']:
        """validate before create instance; if failed, raise error"""
        if path.exists() and path.is_file():
            return cls(name=name, path=path)
        raise FileNotFoundError(str(path))

    # define `__eq__` & `__hash__` to use `set` collection of this class
    def __eq__(self, other: 'ModuleFile') -> bool:  # type: ignore[override]
        if not isinstance(other, ModuleFile):  # include subclasses
            return False
        return self.path.resolve() == other.path.resolve()

    def __hash__(self):
        return hash((self.__class__.__name__, str(self.path.resolve())))


@dataclass
class ModulePackage(Module):
    """Module as packages, with folder name the same as module name and a `__init__` file.

    Notice that builtin `module.__path__` is a list instead of single file, intended to be designed
    for `native namespace package`, which is not unnessary to take into account here for different native
    namesapce packages cannot coexists in same project folder.
    """

    def get_submod(
        self,
        submod_name: str,
        search_for_suffixes: Tuple[str, ...] = DEFAULT_SEARCH_FOR_SUFFIXES,
    ) -> Optional[Module]:
        """find submodule of the package"""
        if submod_file := self.get_submod_file(submod_name, search_for_suffixes):
            return submod_file
        if submod_pkg := self.get_submod_pkg(submod_name):
            return submod_pkg
        return None

    def get_submod_file(
        self,
        submod_name: str,
        search_for_suffixes: Tuple[str, ...] = DEFAULT_SEARCH_FOR_SUFFIXES,
    ) -> Optional[ModuleFile]:
        """find file submodule of the package"""
        for _suffix in search_for_suffixes:
            submod_path = self.path / (submod_name + _suffix)
            if submod_file := ModuleFile.create_or_null(name=submod_name, path=submod_path):
                return submod_file
        return None

    def get_submod_pkg(self, submod_name: str) -> Optional['ModulePackage']:
        """find package submodule of the package"""
        submod_path = self.path / submod_name
        return ModulePackage.create_or_null(name=submod_name, path=submod_path)

    def get_dunder_init_mod_file(
        self,
        search_for_suffixes: Tuple[str, ...] = DEFAULT_SEARCH_FOR_SUFFIXES,
    ) -> Optional[ModuleFile]:
        """`__init__.*` file of the package"""
        for _suffix in search_for_suffixes:
            dunder_init_path = self.path / ('__init__' + _suffix)
            # use package name as mod file name
            if dunder_init_file := ModuleFile.create_or_null(
                name=self.name, path=dunder_init_path
            ):
                return dunder_init_file

        # dunder init file may not exists in cases of `native namespace package`
        return None

    @property
    def is_native_namespace(
        self,
        search_for_suffixes: Tuple[str, ...] = DEFAULT_SEARCH_FOR_SUFFIXES,
    ) -> bool:
        """dunder init file may not exists when self is `native namespace package`"""
        return self.get_dunder_init_mod_file(search_for_suffixes) is None

    @classmethod
    def create_or_null(cls, name: str, path: Path) -> Optional['ModulePackage']:
        """validate before create instance; if failed, return None"""
        if path.exists() and path.is_dir():
            return cls(name=name, path=path)
        return None

    @classmethod
    def create_or_err(cls, name: str, path: Path) -> Optional['ModulePackage']:
        """validate before create instance; if failed, raise error"""
        if path.exists() and path.is_dir():
            return cls(name=name, path=path)
        raise FileNotFoundError(str(path))

    # define `__eq__` & `__hash__` to use `set` collection of this class
    def __eq__(self, other: 'ModulePackage') -> bool:  # type: ignore[override]
        if not isinstance(other, ModulePackage):  # include subclasses
            return False
        return self.path.resolve() == other.path.resolve()

    def __hash__(self):
        return hash((self.__class__.__name__, str(self.path.resolve())))


class ModuleImportsNode:
    """module with dependent imports info"""

    # instance attributes
    mod: Module
    project_dir: Path
    imports: List['ModuleImportsNode']  # DO NOT use `Self` for it is introduced until 3.11

    code: Optional[str]  # import statement code

    def __init__(
        self,
        mod: Module,
        project_dir: Path,
        imports: List['ModuleImportsNode'] = None,
        **kwargs,
    ):
        """constructor"""
        self.mod = mod
        self.imports = imports if imports is not None else []

        # Project is the directory that look for python modules, it is usually the current work directory.
        # It is essential for resolving imports; if imported module is outside of the project directory, it
        # will not be resolved and be regarded as site-packages.
        self.project_dir = project_dir.resolve()

        # extra attributes
        self.code = kwargs.get('code')

    @property
    def name(self) -> str:
        """getter of `name`"""
        return self.mod.name

    @property
    def path(self) -> Path:
        """getter of `path`"""
        return self.mod.path

    def __iter__(self) -> Iterator['ModuleImportsNode']:
        """ iterate descendants; REMINDER: this method DOES NOT provide safeguards
        against infinite recursion 
        """
        yield self
        for _node in self.imports:
            yield from _node

    def _graph_ml(
            self, 
            node_type: str | None = None, 
            ignore_pruned: bool = True,
        ) -> ET.Element:
        """represent the ast node as GraphML (xml specs for describe graph structure)"""
        doc = ET.Element('graphml', xmlns='http://graphml.graphdrawing.org/xmlns')
        graph_element = ET.SubElement(
            doc,
            'graph',
            id=str(self.project_dir),
            edgedefault='directed',
        )

        # declare extra data keys: "type" & "code"
        ET.SubElement(
            doc,
            'key',
            id='type',
            attrib={
                'for': 'node',
                'attr.name': 'type',
                'attr.type': 'string',
            },
        )

        ET.SubElement(
            doc,
            'key',
            id='code',
            attrib={
                'for': 'all',
                'attr.name': 'code',
                'attr.type': 'string',
            },
        )

        # use relative path to project directory to simplify the output
        simplified_path = self.path.relative_to(self.project_dir)
        main_node_element_id = str(simplified_path)
        main_node_element = ET.SubElement(graph_element, 'node', id=main_node_element_id)

        # The graphml spec requires tag attributes limited to "id"; other attribute-like
        # data should be cast as children nodes, which allow only tags of `desc`, `data`,
        # `port`, `graph` & `locator`.
        if node_type:
            main_node_type_element = ET.SubElement(main_node_element, 'data', key='type')
            main_node_type_element.text = node_type

        if self.code:
            main_node_data_element = ET.SubElement(main_node_element, 'data', key='code')
            main_node_data_element.text = self.code

        # Most graph util libraries like `networkx` DOES NOT support nested graph nodes,
        # so with further graph analysis token into consideration, nodes should be
        # flattened, not nested.
        if self.imports:
            for _import_node in self.imports:
                # pruned edge
                if isinstance(_import_node, PrunedImportsNode):
                    if ignore_pruned:
                        continue

                    pruned_node_edge_element = ET.SubElement(
                        graph_element,
                        'edge',
                        source=main_node_element_id,
                        target=str(_import_node.path.relative_to(_import_node.project_dir)),
                    )

                    if _import_node.code:
                        _node_data_element = ET.SubElement(pruned_node_edge_element, 'data', key='code')
                        _node_data_element.text = _import_node.code

                    continue

                # get subgraph
                imported_doc = _import_node.graph_ml(ignore_pruned=ignore_pruned)
                imported_node_elements = imported_doc.findall('{*}graph/{*}node')
                imported_main_node_element = imported_node_elements[0]
                imported_edge_elements = imported_doc.findall('{*}graph/{*}edge')

                # create edge
                main_node_edge_element = ET.SubElement(
                    graph_element,
                    'edge',
                    source=main_node_element_id,
                    target=imported_main_node_element.get('id'),
                )

                # place code of import node to edge
                code_data = imported_main_node_element.find("{*}data[@key='code']")

                # REMINDER: DO NOT rely on `code_data` boolean test; element without
                # children will be regarded as False
                if code_data is not None:
                    main_node_edge_element.append(code_data)
                    imported_main_node_element.remove(code_data)

                # flatten children nodes & edges
                graph_element.extend(imported_node_elements)
                graph_element.extend(imported_edge_elements)

        return doc

    def graph_ml(self, ignore_pruned: bool = True) -> ET.Element:
        """specify `node_type` as "module" """
        return self._graph_ml(node_type='module', ignore_pruned=ignore_pruned)

    def repr_element(self) -> ET.Element:
        """represent the ast node as xml-like node"""
        return self.graph_ml()

    def __repr__(self) -> str:
        """print element tree with indent xml-like format"""
        root = self.repr_element()
        ET.indent(root, space=' ' * 2, level=0)
        return ET.tostring(root, encoding='unicode', method='xml')

    def __str__(self) -> str:
        return self.__repr__()


class FileModuleImportsNode(ModuleImportsNode):
    """module of single file with dependent imports info"""

    mod: ModuleFile

    def graph_ml(self, ignore_pruned: bool = True) -> ET.Element:
        """specify `node_type` as "file" """
        return self._graph_ml(node_type='file', ignore_pruned=ignore_pruned)


class PackageModuleImportsNode(ModuleImportsNode):
    """module of package with dependent imports info"""

    mod: ModulePackage

    def graph_ml(self, ignore_pruned: bool = True) -> ET.Element:
        """specify `node_type` as "package" """
        return self._graph_ml(node_type='package', ignore_pruned=ignore_pruned)


class PrunedImportsNode(ModuleImportsNode):
    """Module that refers to another; it is used to avoid resolving nodes that
    have already resolved, as well as circular imports.
    """

    def __init__(self, mod: Module, project_dir: Path, **kwargs):
        """constructor"""
        # pass imports as empty to avoid resolving
        super().__init__(mod, project_dir, imports=[], **kwargs)

    def graph_ml(self, ignore_pruned: bool = True) -> ET.Element:
        """ DO NOT call this method for pruned import """
        _ = ignore_pruned
        raise NotImplementedError
