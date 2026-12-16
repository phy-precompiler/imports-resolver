"""Compatible layer for `phy-core`. This submodule should be removed after adding
`phy-core` as dependency.
"""
# mypy: ignore-errors

# imports
import ast as builtin_ast
import token as builtin_token
import tokenize as builtin_tokenize
import xml.etree.ElementTree as ET
from abc import ABC
from dataclasses import dataclass
from dataclasses import fields as dataclass_fields
from pathlib import Path
from types import EllipsisType, NoneType, NotImplementedType
from typing import Any, Callable, ClassVar, Dict, List, Optional, Tuple, Type, Union

# typings
BuiltinAST = Type[builtin_ast.AST]
ConstantType = Union[
    bool, int, float, complex, str, bytes, NoneType, EllipsisType, NotImplementedType
]


@dataclass(eq=False, frozen=True, slots=True, repr=False)
class AstNode(ABC):
    """Base class for `phy` AST node.

    Use `(frozen=True, slots=True)` to make instance immutable and improve performance. Use `eq=False` to
    forbid comparison between ast nodes and overwrite `__hash__`.
    """

    # class attributes
    @classmethod
    def get_builtin_cls(cls) -> Optional[BuiltinAST]:
        """if there is a corresponding builtin AST node, then `builtin_cls` is not None"""
        return getattr(builtin_ast, cls.__name__, None)

    class Meta:
        """Define class attributes in dataclass is confusing (though it is available by using `ClassVar` annotation).
        Hence the class scope attribute is organized in internal class named `Meta`.
        """

        opt_fields: ClassVar[Tuple[str, ...]] = tuple()  # names of optional fields
        seq_fields: ClassVar[Tuple[str, ...]] = tuple()  # names of sequence fields
        sp_none_seq_fields: ClassVar[Tuple[str, ...]] = (
            tuple()
        )  # names of sequence fields that have special meaning when assigned with None than empty list
        base_fields: ClassVar[Tuple[str, ...]] = (
            tuple()
        )  # names of ASDL base fields: (identifier, int, string, constant), extra attrs incliuded
        extra_attrs: ClassVar[Tuple[str, ...]] = (
            'lineno',
            'col_offset',
            'end_lineno',
            'end_col_offset',
        )

        has_extra_attrs: ClassVar[bool] = (
            False  # whether has extra attributes (lineno, col_offset, end_lineno, end_col_offset)
        )
        cls_as_instance: ClassVar[bool] = (
            False  # operators & ctx flags can be used in fields without instantiating
        )

    def copy(self, **kwargs) -> 'AstNode':
        """Assign specified fields and copy all others from existed AST node;
        skip if specified fields are not in AST node.
        """
        _field_names_set = set()
        for _field in dataclass_fields(self):
            _field_name = _field.name
            _field_names_set.add(_field_name)

            if _field_name not in kwargs:
                kwargs[_field_name] = getattr(self, _field_name)

        # Remove non-field item; DO NOT directly iterate over dict or dict.keys(), or
        # "RuntimeError: dictionary changed size during iteration" will raised
        for _key in tuple(kwargs.keys()):
            if _key not in _field_names_set:
                kwargs.pop(_key)

        return self.__class__(**kwargs)

    @classmethod
    def empty(cls) -> 'AstNode':
        """If AST node class satisfy the following conditions:
         + it has no extra attributes (lineno & col offset);
         + all fields should either be optional or sequence;

        then such AST can be instantiating as "empty" one, with all optional fields assigned to None,
        and all sequence fields assigned to empty list. For example, `arguments` AST type.
        """
        if cls.Meta.has_extra_attrs:
            raise TypeError(f'{cls.__name__} cannot be empty.')

        kwargs = dict()
        for _field in dataclass_fields(cls):
            _field_name = _field.name

            if _field_name in cls.Meta.opt_fields:
                kwargs[_field_name] = None
            elif _field_name in cls.Meta.seq_fields:
                kwargs[_field_name] = []
            else:
                raise TypeError(f'Field {_field_name} of {cls.__name__} cannot be empty.')

        return cls(**kwargs)

    def to_builtin_ast(self) -> builtin_ast.AST:
        """convert to builtin ast node"""
        builtin_cls = self.get_builtin_cls()
        if builtin_cls is None:
            raise TypeError(f'{self.__class__.__name__} has no corresponding builtin AST type.')

        kwargs = dict()
        for _field in dataclass_fields(self):
            _field_name = _field.name
            _field_obj = getattr(self, _field_name)

            # SPECIAL CASE 0: if field assigned with operater or ctx flag class, set it to instance
            if (
                isinstance(_field_obj, type)
                and (_field_cls_meta := getattr(_field_obj, 'Meta', None))
                and getattr(_field_cls_meta, 'cls_as_instance', False)
            ):
                _field_obj = _field_obj()

            # seq fields
            if _field_name in self.Meta.seq_fields:
                # SPECIAL CASE 1: if list field assigned with default value as None, set it to empty list
                if _field_obj is None:
                    _field_obj = []

                builtin_field_obj = []
                for _sub_field_obj in _field_obj:
                    if isinstance(_sub_field_obj, AstNode):
                        builtin_field_obj.append(_sub_field_obj.to_builtin_ast())
                    else:
                        builtin_field_obj.append(_sub_field_obj)

            # opt fields & base type fields
            else:
                if isinstance(_field_obj, AstNode):
                    builtin_field_obj = _field_obj.to_builtin_ast()
                else:  # `_field_obj is None` included
                    builtin_field_obj = _field_obj

            kwargs[_field_name] = builtin_field_obj

        # pylint: disable=not-callable
        return builtin_cls(**kwargs)

    def __hash__(self) -> int:
        """Define hash method to allow `phy` ast node as dict keys or set elements."""
        return id(self)

    def repr_element(self, ignore_extra_attrs: bool = True) -> ET.Element:
        """represent the ast node as xml-like node"""
        cls_name = self.__class__.__name__

        # SPECIAL CASE 0: Constant AST; use value type as tag name
        tag_name = (
            cls_name if cls_name != 'Constant' else getattr(self, 'value').__class__.__name__
        )
        root = ET.Element(tag_name)

        for _field in dataclass_fields(self):
            _field_name = _field.name
            _field_obj = getattr(self, _field_name)

            # SPECIAL CASE 0: Constant AST; use value as inner Text instead of attributes
            if cls_name == 'Constant' and _field_name == 'value':
                continue

            # whether ignore extra attributes
            if ignore_extra_attrs and _field_name in self.Meta.extra_attrs:
                continue

            # SPECIAL CASE 1: if field assigned with operater or ctx flag class, set it to instance
            if (
                isinstance(_field_obj, type)
                and (_field_cls_meta := getattr(_field_obj, 'Meta', None))
                and getattr(_field_cls_meta, 'cls_as_instance', False)
            ):
                _field_obj = _field_obj()

            # fields of builtin type are regarded as attributes
            if _field_name in self.Meta.base_fields:
                if _field_obj is not None:
                    root.set(_field_name, str(_field_obj))

            # other fields are regarded as children nodes
            else:
                # field is list
                if _field_name in self.Meta.seq_fields:
                    # SPECIAL CASE 2: if list field assigned with default value as None, set it to empty list
                    if _field_obj is None:
                        _field_obj = []

                    field_element = ET.Element(_field_name)
                    for _field_sub_obj in _field_obj:
                        if isinstance(_field_sub_obj, AstNode):
                            field_element.append(_field_sub_obj.repr_element())
                        else:
                            # REMINDER: DO NOT confuse plain None with ast Constant with None
                            field_element.append(ET.Element('None'))

                    root.append(field_element)

                # field is optional
                elif _field_name in self.Meta.opt_fields:
                    if _field_obj is not None:
                        root.append(_field_obj.repr_element())

                else:
                    # `ctx` & extra attributes, even defined as required in ASDL, can be None for conveniently
                    # assign it later
                    if _field_obj is not None:
                        root.append(_field_obj.repr_element())

        # SPECIAL CASE 0: Constant AST; use value as inner Text
        if cls_name == 'Constant':
            root.text = repr(getattr(self, 'value'))

        return root

    def __repr__(self):
        root = self.repr_element()
        ET.indent(root, space=' ' * 2, level=0)
        return ET.tostring(root, encoding='unicode', method='xml')


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class mod(AstNode):
    """mod = Module(stmt* body, type_ignore* type_ignores)
    | Interactive(stmt* body)
    | Expression(expr body)
    | FunctionType(expr* argtypes, expr returns)"""

    class Meta(AstNode.Meta):
        """meta of `mod`"""

        namespace = None


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class TypeIgnore(AstNode):
    """TypeIgnore(int lineno, string tag)"""

    lineno: int
    tag: str

    class Meta(AstNode.Meta):
        """meta of `TypeIgnore`"""

        base_fields = ('lineno', 'tag')


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class Module(mod):
    """Module(stmt* body, type_ignore* type_ignores)"""

    body: List['stmt']
    type_ignores: List[TypeIgnore]

    class Meta(mod.Meta):
        """meta of `Module`"""

        seq_fields = ('body', 'type_ignores')


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class alias(AstNode):
    """alias = ( identifier name, identifier? asname )
    attributes (int lineno, int col_offset, int? end_lineno, int? end_col_offset)"""

    name: str
    asname: Optional[str] = None
    lineno: Optional[int] = None
    col_offset: Optional[int] = None
    end_lineno: Optional[int] = None
    end_col_offset: Optional[int] = None

    class Meta(AstNode.Meta):
        """meta of `alias`"""

        opt_fields = ('asname',)
        base_fields = ('name', 'asname', 'lineno', 'col_offset', 'end_lineno', 'end_col_offset')
        has_extra_attrs = True


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class expr(AstNode):
    """expr = BoolOp(boolop op, expr* values)
    | NamedExpr(expr target, expr value)
    | BinOp(expr left, operator op, expr right)
    | UnaryOp(unaryop op, expr operand)
    | Lambda(arguments args, expr body)
    | IfExp(expr test, expr body, expr orelse)
    | Dict(expr* keys, expr* values)
    | Set(expr* elts)
    | ListComp(expr elt, comprehension* generators)
    | SetComp(expr elt, comprehension* generators)
    | DictComp(expr key, expr? value, comprehension* generators)
    | GeneratorExp(expr elt, comprehension* generators)
    | Await(expr value)
    | Yield(expr? value)
    | YieldFrom(expr value)
    | Compare(expr left, cmpop* ops, expr* comparators)
    | Call(expr func, expr* args, keyword* keywords)
    | FormattedValue(expr value, int conversion, expr? format_spec)
    | Interpolation(expr value, constant str, int conversion, expr? format_spec)
    | JoinedStr(expr* values)
    | TemplateStr(expr* values)
    | Constant(constant value, string? kind)
    | Attribute(expr value, identifier attr, expr_context ctx)
    | Subscript(expr value, expr slice, expr_context ctx)
    | Starred(expr value, expr_context ctx)
    | Name(identifier id, expr_context ctx)
    | List(expr* elts, expr_context ctx)
    | Tuple(expr* elts, expr_context ctx)
    | Slice(expr? lower, expr? upper, expr? step)
    attributes (int lineno, int col_offset, int? end_lineno, int? end_col_offset)"""

    class Meta(AstNode.Meta):
        """meta of `expr`"""

        namespace = None


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class Constant(expr):
    """Constant(constant value, string? kind)"""

    value: ConstantType
    kind: Optional[str] = None
    lineno: Optional[int] = None
    col_offset: Optional[int] = None
    end_lineno: Optional[int] = None
    end_col_offset: Optional[int] = None

    class Meta(expr.Meta):
        """meta of `Constant`"""

        opt_fields = ('kind',)
        base_fields = ('value', 'kind', 'lineno', 'col_offset', 'end_lineno', 'end_col_offset')
        has_extra_attrs = True


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class stmt(AstNode):
    """stmt = FunctionDef(identifier name, arguments args, stmt* body, expr* decorator_list, expr? returns, string? type_comment, type_param* type_params)
    | AsyncFunctionDef(identifier name, arguments args, stmt* body, expr* decorator_list, expr? returns, string? type_comment, type_param* type_params)
    | ClassDef(identifier name, expr* bases, keyword* keywords, stmt* body, expr* decorator_list, type_param* type_params)
    | Return(expr? value)
    | Delete(expr* targets)
    | Assign(expr* targets, expr value, string? type_comment)
    | TypeAlias(expr name, type_param* type_params, expr value)
    | AugAssign(expr target, operator op, expr value)
    | AnnAssign(expr target, expr annotation, expr? value, int simple)
    | For(expr target, expr iter, stmt* body, stmt* orelse, string? type_comment)
    | AsyncFor(expr target, expr iter, stmt* body, stmt* orelse, string? type_comment)
    | While(expr test, stmt* body, stmt* orelse)
    | If(expr test, stmt* body, stmt* orelse)
    | With(withitem* items, stmt* body, string? type_comment)
    | AsyncWith(withitem* items, stmt* body, string? type_comment)
    | Match(expr subject, match_case* cases)
    | Raise(expr? exc, expr? cause)
    | Try(stmt* body, excepthandler* handlers, stmt* orelse, stmt* finalbody)
    | TryStar(stmt* body, excepthandler* handlers, stmt* orelse, stmt* finalbody)
    | Assert(expr test, expr? msg)
    | Import(alias* names, int? is_lazy)
    | ImportFrom(identifier? module, alias* names, int? level, int? is_lazy)
    | Global(identifier* names)
    | Nonlocal(identifier* names)
    | Expr(expr value)
    | Pass()
    | Break()
    | Continue()
    attributes (int lineno, int col_offset, int? end_lineno, int? end_col_offset)"""

    class Meta(AstNode.Meta):
        """meta of `stmt`"""

        namespace = None


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class Import(stmt):
    """Import(alias* names, int? is_lazy)"""

    names: List['alias']
    is_lazy: Optional[int] = None
    lineno: Optional[int] = None
    col_offset: Optional[int] = None
    end_lineno: Optional[int] = None
    end_col_offset: Optional[int] = None

    class Meta(stmt.Meta):
        """meta of `Import`"""

        opt_fields = ('is_lazy',)
        seq_fields = ('names',)
        base_fields = ('is_lazy', 'lineno', 'col_offset', 'end_lineno', 'end_col_offset')
        has_extra_attrs = True


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class ImportFrom(stmt):
    """ImportFrom(identifier? module, alias* names, int? level, int? is_lazy)"""

    module: Optional[str] = None
    names: List['alias'] = None
    level: Optional[int] = None
    is_lazy: Optional[int] = None
    lineno: Optional[int] = None
    col_offset: Optional[int] = None
    end_lineno: Optional[int] = None
    end_col_offset: Optional[int] = None

    class Meta(stmt.Meta):
        """meta of `ImportFrom`"""

        opt_fields = ('module', 'level', 'is_lazy')
        seq_fields = ('names',)
        base_fields = (
            'module',
            'level',
            'is_lazy',
            'lineno',
            'col_offset',
            'end_lineno',
            'end_col_offset',
        )
        has_extra_attrs = True


class NodeVisitor:
    """this base class ensure that all AST nodes are visited"""

    # instance attributes
    method_map: Dict[type[AstNode], Callable]

    def __init__(self):
        """constructor"""
        self.method_map = dict()

    def visit(self, node: AstNode, *args, **kwargs) -> Any:
        """Method to visit a node; it is preferred to call this method instead of specific `visit_Xxx` unless
        the exact type of visited node is known.

        Additional arguments can be attached via *args & **kwargs."""
        cls = node.__class__
        visit_method = self.method_map.get(cls)

        if visit_method is None:
            method_name = 'visit_' + cls.__name__
            visit_method = getattr(self, method_name, None)
            self.method_map[cls] = visit_method

        if visit_method:
            return visit_method(node, *args, **kwargs)
        elif isinstance(node, AstNode):
            return self.generic_visit(node, *args, **kwargs)

    def generic_visit(self, node: AstNode, *args, **kwargs) -> Any:
        """called if no explicit visitor function exists for a node"""
        # iterate over fields
        for _field in dataclass_fields(node):
            _field_name = _field.name
            _field_obj = getattr(node, _field_name)

            # SPECIAL CASE 0: if field assigned with operater or ctx flag class, set it to instance
            if (
                isinstance(_field_obj, type)
                and (_field_cls_meta := getattr(_field_obj, 'Meta', None))
                and getattr(_field_cls_meta, 'cls_as_instance', False)
            ):
                _field_obj = _field_obj()

            # seq fields
            if _field_name in node.Meta.seq_fields:
                # SPECIAL CASE 1: if list field assigned with default value as None, set it to empty list
                if _field_obj is None:
                    _field_obj = []

                for _sub_field_obj in _field_obj:
                    if isinstance(_sub_field_obj, AstNode):
                        self.visit(_sub_field_obj, *args, **kwargs)

            # opt fields & base type fields
            else:
                if isinstance(_field_obj, AstNode):
                    self.visit(_field_obj, *args, **kwargs)

    def visit_Constant(self, node: Constant, *args, **kwargs) -> Any:
        """visit `Constant` AST node"""
        node_value = node.value
        if isinstance(node_value, bool):  # should be placed before `int`
            visitor_name = 'NameConstant'
        elif node_value is None:
            visitor_name = 'NameConstant'
        elif isinstance(node_value, (int, float, complex)):
            visitor_name = 'Num'
        elif isinstance(node_value, str):
            visitor_name = 'Str'
        elif isinstance(node_value, bytes):
            visitor_name = 'Bytes'
        elif node_value is Ellipsis:
            visitor_name = 'Ellipsis'
        else:
            raise NotImplementedError

        method_name = 'visit_' + visitor_name
        if visit_method := getattr(self, method_name, None):
            # pylint: disable=not-callable
            return visit_method(node, *args, **kwargs)
        return self.generic_visit(node, *args, **kwargs)


class GeneratedParser:
    """Minimal parser that generates `phy` ast nodes; only `Import` & `ImportFrom` statements
    are parsed. DO replace this with actual `phy` parser.
    """

    # instance attributes
    _mod_ast: mod | None

    def __init__(self, stmts: List[stmt] | None = None):
        """RENINDER: though imports statements will not be missed, they may lost the original
        structures, for example, import statements within functions are flattened to module
        level. This will finally addressed by replacement with actual phy parser.
        """
        self._mod_ast = Module(body=stmts, type_ignores=[]) if stmts else None

    class _BuiltinImportAstVisitor(builtin_ast.NodeVisitor):
        """inner class to gather builtin imports"""

        # instance attributes
        imported_ast_nodes: List[Import | ImportFrom]

        def __init__(self):
            """constructor"""
            super().__init__()
            self.imported_ast_nodes = []

        def visit_Import(self, node: builtin_ast.Import):
            """override `visit_Import` method"""
            self.imported_ast_nodes.append(
                Import(
                    names=[
                        alias(
                            name=_builtin_alias.name,
                            asname=_builtin_alias.asname,
                            lineno=_builtin_alias.lineno,
                            col_offset=_builtin_alias.col_offset,
                            end_lineno=_builtin_alias.end_lineno,
                            end_col_offset=_builtin_alias.end_col_offset,
                        )
                        for _builtin_alias in node.names
                    ],
                    is_lazy=None,
                    lineno=node.lineno,
                    col_offset=node.col_offset,
                    end_lineno=node.end_lineno,
                    end_col_offset=node.end_col_offset,
                )
            )
            self.generic_visit(node)

        def visit_ImportFrom(self, node: builtin_ast.ImportFrom):
            """override `visit_ImportFrom` method"""
            self.imported_ast_nodes.append(
                ImportFrom(
                    module=node.module,
                    names=[
                        alias(
                            name=_builtin_alias.name,
                            asname=_builtin_alias.asname,
                            lineno=_builtin_alias.lineno,
                            col_offset=_builtin_alias.col_offset,
                            end_lineno=_builtin_alias.end_lineno,
                            end_col_offset=_builtin_alias.end_col_offset,
                        )
                        for _builtin_alias in node.names
                    ],
                    level=node.level,
                    is_lazy=None,
                    lineno=node.lineno,
                    col_offset=node.col_offset,
                    end_lineno=node.end_lineno,
                    end_col_offset=node.end_col_offset,
                )
            )
            self.generic_visit(node)

    @classmethod
    def parse_file(cls, file: Path) -> 'GeneratedParser':
        """parse code file as ast root node"""
        # get file encoding by builtin tokenizer
        _encoding = 'utf-8'  # default encoding
        with builtin_tokenize.open(file) as _f:
            for _tok in builtin_tokenize.generate_tokens(_f.readline):
                if _tok.type == builtin_token.ENCODING:
                    _encoding = _tok.string
                break  # encoding token is placed first or omitted

        # parse code file; may throw syntax error
        with file.open('r', encoding=_encoding) as _f:
            _builtin_mod_ast = builtin_ast.parse(_f.read(), filename=str(file))

            _builtin_imports_visitor = cls._BuiltinImportAstVisitor()
            _builtin_imports_visitor.visit(_builtin_mod_ast)
            return cls(_builtin_imports_visitor.imported_ast_nodes)

    def start(self) -> mod | None:
        """start entry"""
        return self._mod_ast


def unparse(node: AstNode) -> str:
    """ unparse `phy` AST; this is only an compatible version """
    _builtin_ast = None
    if isinstance(node, Import):
        _builtin_ast = builtin_ast.Import(
            names=[
                alias(
                    name=_builtin_alias.name,
                    asname=_builtin_alias.asname,
                    lineno=_builtin_alias.lineno,
                    col_offset=_builtin_alias.col_offset,
                    end_lineno=_builtin_alias.end_lineno,
                    end_col_offset=_builtin_alias.end_col_offset,
                )
                for _builtin_alias in node.names
            ],
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.end_lineno,
            end_col_offset=node.end_col_offset,
        )

    elif isinstance(node, ImportFrom):
        _builtin_ast = builtin_ast.ImportFrom(
            module=node.module,
            names=[
                alias(
                    name=_builtin_alias.name,
                    asname=_builtin_alias.asname,
                    lineno=_builtin_alias.lineno,
                    col_offset=_builtin_alias.col_offset,
                    end_lineno=_builtin_alias.end_lineno,
                    end_col_offset=_builtin_alias.end_col_offset,
                )
                for _builtin_alias in node.names
            ],
            level=node.level,
            is_lazy=None,
            lineno=node.lineno,
            col_offset=node.col_offset,
            end_lineno=node.end_lineno,
            end_col_offset=node.end_col_offset,
        )
    else:
        raise TypeError(f'{node.__class__.__name__} is neither `Import` nor `ImportFrom`')

    return builtin_ast.unparse(builtin_ast.fix_missing_locations(_builtin_ast))
