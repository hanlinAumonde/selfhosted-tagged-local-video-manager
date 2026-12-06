"""
Guards on which direction dependencies are allowed to point.

These assert structure, not behaviour. They exist because a reversed import is invisible
in review and in green tests — it only shows up later, as a service that cannot be reused
and a test suite that has to build a GraphQL schema to exercise a file walk.
"""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[2] / "src"

# Presentation modules: they define the strawberry types the schema is built from.
#: Beanie documents live in their own ``*_model.py`` modules (project naming rule), so the
#: suffix identifies them without a hand-kept list that a new collection could be missing from.
DOCUMENT_MODULE_SUFFIX = "_model"


def _is_document_module(name: str) -> bool:
    return name.endswith(DOCUMENT_MODULE_SUFFIX)


PRESENTATION_MODULES = {
    "src.schema.types.video_type",
    "src.schema.types.fileBrowse_type",
    "src.schema.types.search_type",
    "src.schema.types.migration_type",
    "src.schema.types.scalars",
    "src.schema.types.account_type",
}


def _imported_modules(path: Path) -> set[str]:
    """Every module name a file imports, whether via ``import x`` or ``from x import y``."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _service_modules() -> list[Path]:
    """Every module under features/, minus the ones that are a delivery surface."""
    return sorted(
        p for p in (SRC / "features").rglob("*.py")
        if "__pycache__" not in p.parts and not p.name.endswith("_router.py")
    )


def _relative(path: Path) -> str:
    return path.relative_to(SRC.parent).as_posix()


class TestServicesDoNotDependOnGraphQL:
    """GraphQL is one delivery channel among several — there is also a REST router, and
    background tasks with no request at all. A service that builds strawberry types can
    only ever be called from a resolver, and drags schema construction into every test
    that touches it."""

    def test_no_service_imports_strawberry(self):
        offenders = [
            _relative(path)
            for path in _service_modules()
            if "strawberry" in _imported_modules(path)
        ]

        assert offenders == [], f"services importing strawberry: {offenders}"

    def test_no_service_imports_a_presentation_type_module(self):
        offenders = {
            _relative(path): sorted(_imported_modules(path) & PRESENTATION_MODULES)
            for path in _service_modules()
            if _imported_modules(path) & PRESENTATION_MODULES
        }

        assert offenders == {}, f"services importing GraphQL types: {offenders}"


def _document_classes_queried(path: Path) -> list[str]:
    """
    Every ``Document.method(...)`` call in a file on a class imported from a document
    module: ``VideoModel.find(...)``, ``UserModel.get(...)`` and the like. Every method
    called on the class itself reaches the database.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    documents = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module and _is_document_module(node.module)
        for alias in node.names
    }
    return sorted(
        f"{node.func.value.id}.{node.func.attr}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in documents
    )


class TestTheGraphQLLayerDoesNotQueryTheDatabase:
    """Services may hand documents to the GraphQL layer, and a mapping like
    ``Video.from_mongoDB`` may name the class to annotate them, but only to read fields:
    a query written in a type or a resolver is one no service can reuse. This catches a
    query on the class; a write through a document instance (``video.save()``) cannot be
    told apart from other method calls statically and is left to review."""

    def test_no_resolver_or_schema_module_queries_a_document_class(self):
        offenders = {}
        for layer in ("resolvers", "schema"):
            for path in sorted((SRC / layer).rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                queried = _document_classes_queried(path)
                if queried:
                    offenders[_relative(path)] = queried

        assert offenders == {}, f"GraphQL layer querying documents: {offenders}"


#: Features whose job is to run background work over what the other features own. They
#: read the catalogue and the directory tree; nothing reads them back.
JOB_FEATURES = {"migration"}


def _owning_feature(path: Path) -> str:
    """Which feature package a file under features/ belongs to."""
    return path.relative_to(SRC / "features").parts[0]


class TestJobFeaturesAreLeaves:
    """A feature that runs background work depends on the features it acts upon —
    migration moves catalog records and updates browsing's directory metadata. The reverse
    must not happen.

    It is tempting when a reader needs one fact a job knows ("is this file spoken for?"),
    and importing the job's helper is the shortest way to get it. The cost only shows up
    later: the two features can no longer be read, tested or reused apart, and the next
    kind of job has nowhere to publish the same fact from. Such a fact belongs behind an
    abstraction in platform/ that both sides can reach — ``PathLockRegistry`` is the one
    that exists for this question."""

    def test_no_feature_imports_a_job_feature(self):
        offenders = {}
        for path in sorted((SRC / "features").rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            owner = _owning_feature(path)
            if owner in JOB_FEATURES:
                continue
            leaked = sorted(
                name for name in _imported_modules(path)
                if _feature_of(name) in JOB_FEATURES
            )
            if leaked:
                offenders[_relative(path)] = leaked

        assert offenders == {}, f"features importing a job feature: {offenders}"


def _feature_of(module_name: str) -> str | None:
    """Which feature package a module name belongs to, or None if it names no feature."""
    parts = module_name.split(".")
    if len(parts) >= 3 and parts[0] == "src" and parts[1] == "features":
        return parts[2]
    return None


class TestPlatformStaysGeneric:
    """The platform packages are the reusable core: they may be imported by features, and
    must never import one."""

    def test_platform_does_not_import_a_feature(self):
        offenders = {}
        for path in (SRC / "platform").rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            leaked = sorted(
                name for name in _imported_modules(path) if name.startswith("src.features")
            )
            if leaked:
                offenders[_relative(path)] = leaked

        assert offenders == {}, f"platform modules importing features: {offenders}"

    # Scenario: the platform layer does not lean on the web framework for its threads
    #   Given every module under src/platform
    #   When their imports are scanned
    #   Then none imports fastapi — the worker process has no FastAPI, and both processes
    #       must offload IO the same way
    def test_platform_does_not_import_fastapi(self):
        offenders = sorted(
            _relative(path)
            for path in (SRC / "platform").rglob("*.py")
            if "__pycache__" not in path.parts
            and any(
                name == "fastapi" or name.startswith("fastapi.")
                for name in _imported_modules(path)
            )
        )

        assert offenders == [], f"platform modules importing fastapi: {offenders}"

class TestRedisHasOneOwner:
    """Every Redis connection, key name and "Redis is down" policy lives in
    ``src/platform/redis``. A module that builds its own client is a second answer to all
    three — another pool, another timeout, another prefix concatenation."""

    # Scenario: only the Redis platform module talks to Redis directly
    #   Given every module under src/
    #   When their imports are scanned
    #   Then the only modules importing redis (redis, redis.asyncio, redis.exceptions, ...)
    #       are under src/platform/redis
    def test_only_the_redis_platform_module_imports_redis(self):
        offenders = _modules_importing("redis", allowed_under=SRC / "platform" / "redis")

        assert offenders == [], f"modules importing redis outside src/platform/redis: {offenders}"

    # Scenario: the queue broker's Redis client stays with the workers
    #   Given every module under src/
    #   When their imports are scanned
    #   Then the only modules importing taskiq_redis are under src/workers — taskiq-redis
    #       builds its own connection pool from a URL and cannot share RedisService's
    def test_only_the_workers_import_taskiq_redis(self):
        offenders = _modules_importing("taskiq_redis", allowed_under=SRC / "workers")

        assert offenders == [], f"modules importing taskiq_redis outside src/workers: {offenders}"


class TestScriptsAreLeaves:
    """Operator scripts (``python -m src.scripts.<name>``) call into the application; the
    application never calls them. "Make sure there is an admin" is a deployment step, and a
    startup path that quietly runs it again is exactly what this guard exists to catch."""

    # Scenario: no application module imports a script
    #   Given every module under src/
    #   When their imports are scanned
    #   Then the only modules importing src.scripts are under src/scripts
    def test_no_application_module_imports_a_script(self):
        offenders = _modules_importing("src.scripts", allowed_under=SRC / "scripts")

        assert offenders == [], f"modules importing src.scripts outside src/scripts: {offenders}"


RAW_COLLECTION_ACCESSORS = {"get_pymongo_collection", "get_motor_collection"}

#: Modules allowed to reach for the raw pymongo collection, each with the reason Beanie
#: cannot express what it does. Keep it empty unless there is no ODM way at all.
RAW_COLLECTION_ALLOWED: dict[str, str] = {}


def _raw_collection_calls(path: Path) -> list[int]:
    """Line numbers where a module calls one of the raw collection accessors."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in RAW_COLLECTION_ACCESSORS
    ]


class TestDatabaseAccessGoesThroughBeanie:
    """Beanie is the one way the application talks to MongoDB. The raw collection skips
    its encoders and model parsing, so field aliases and ObjectId handling have to be
    redone by hand at every call site — and each one is a place that drifts."""

    # Scenario: no application module reaches for the raw collection
    #   Given every module under src/
    #   When their ASTs are scanned for get_pymongo_collection() / get_motor_collection()
    #   Then no module outside RAW_COLLECTION_ALLOWED calls either of them
    def test_no_application_module_reaches_for_the_raw_collection(self):
        offenders = {
            _relative(path): lines
            for path in sorted(SRC.rglob("*.py"))
            if "__pycache__" not in path.parts
            and _relative(path) not in RAW_COLLECTION_ALLOWED
            and (lines := _raw_collection_calls(path))
        }

        assert offenders == {}, f"modules using the raw pymongo collection: {offenders}"


def _modules_importing(package: str, allowed_under: Path) -> list[str]:
    """Modules under src/, outside ``allowed_under``, that import ``package`` or a submodule."""
    return sorted(
        _relative(path)
        for path in SRC.rglob("*.py")
        if "__pycache__" not in path.parts
        and not path.is_relative_to(allowed_under)
        and any(
            name == package or name.startswith(f"{package}.")
            for name in _imported_modules(path)
        )
    )


#: Resolver modules shared by every feature's resolvers rather than belonging to one.
SHARED_RESOLVER_MODULES = {"__init__", "utils"}


class TestResolversAreSplitByFeature:
    """A resolver module per feature, not per GraphQL operation type. Split by operation
    type, one file gathers queries from catalog, library and browsing alike, and the code
    for one capability is scattered over three files."""

    # Scenario: every resolver module is named after a feature
    #   Given the modules under src/resolvers/, minus the shared ones
    #   When their names are compared with the packages under src/features/
    #   Then each is called "<feature>_resolver.py" for a feature that exists
    def test_every_resolver_module_is_named_after_a_feature(self):
        features = {
            p.name for p in (SRC / "features").iterdir()
            if p.is_dir() and p.name != "__pycache__"
        }
        offenders = sorted(
            _relative(path)
            for path in (SRC / "resolvers").glob("*.py")
            if path.stem not in SHARED_RESOLVER_MODULES
            and not (path.stem.endswith("_resolver") and path.stem.removesuffix("_resolver") in features)
        )

        assert offenders == [], f"resolver modules not named after a feature: {offenders}"
