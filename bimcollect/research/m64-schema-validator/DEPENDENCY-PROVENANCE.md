# M64 validator dependency provenance (release review, not approval)

The exact upstream IfcOpenShell validator and native build revision have
been identified. Complete corresponding-source availability, third-party
notices and package redistribution qualification have not been established.

## Identity and independent source evidence

- [PyPI IfcOpenShell 0.9.0.post1](https://pypi.org/project/ifcopenshell/0.9.0.post1/): pinned Linux Python 3.12 wheel SHA-256
  `39fb69217fca787264ada575e10b46b2c038c96f85810bc5275b6b505fa91f7e`.
  PyPI has no provenance attestation for this wheel.
- Both the Python native-core API and compiled library expose the same
  version `0.9.0post1+b5e509b`.
- Official [source commit](https://github.com/IfcOpenShell/IfcOpenShell/commit/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e) is
  `b5e509b223e1ab2c7eb4641211ea05209a2dfa3e`.
- The [official validate.py](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/src/ifcopenshell-python/ifcopenshell/validate.py)
  has Git blob SHA-1 `5d34c9ad52aa416091eae73d0f7c34b16afe07d6`,
  independently matched to the pinned installed 34,714-byte original
  validator SHA-256 `9b05409415c849308d0c244a1fa5b36791f67ec7eb72e1a3dd10089e6755a19d`.
- An immutable [upstream source archive](https://github.com/IfcOpenShell/IfcOpenShell/archive/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e.tar.gz)
  is identifiable; its actual bytes, complete submodules and archive
  SHA-256 have not yet been independently verified.

## Exact Linux CI evidence

The successful [official Linux CI job](https://github.com/IfcOpenShell/IfcOpenShell/actions/runs/38716189191/job/116359336592)
from October 15, 2026 independently confirms the above source checkout,
Rocky Linux 9, Python 3.12.1, GCC 11.5, Release, -O3, shared libraries and
embedded commit SHA, plus dependency-cache checkout
[44a8eaaa4cb30ecacb2c8a2644d804e5cb7e9b95](https://github.com/IfcOpenShell/build-outputs/commit/44a8eaaa4cb30ecacb2c8a2644d804e5cb7e9b95).
The job built and uploaded
`ifcopenshell-python-312-v0.9.0post1-b5e509b-linux64.zip`. Its logs
remain accessible, but its retained artifacts do not. There is no
cryptographic link established between that ZIP and the PyPI wheel.

Official build recipes at the exact commit:
[Linux workflow](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/.github/workflows/build-ifcopenshell-linux.yml),
[build script](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/nix/build-all.py),
[CMake](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/cmake/CMakeLists.txt), and
[packaging script](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/nix/package-zip-archives.py).

The following 17 Git LFS pointers from the
[exact cache revision](https://github.com/IfcOpenShell/build-outputs/tree/44a8eaaa4cb30ecacb2c8a2644d804e5cb7e9b95/Linux/x86_64/install)
are declared SHA-256 identities of cached installation archives. They
are not verified source-archive digests or a complete wheel SBOM.
No LFS payload was retrieved.

| Cached dependency | Declared SHA-256 |
|---|---|
| Boost 1.86.0 | e2c3968043c1dbad7d4a898a556e882c2b86b6bf44086781d2a8c2dfa0df93f9 |
| Eigen 3.4.0 | 2578ff90862abc462d41bcfbf18b73a82208e90b42cef07e8a9ed930f20d022f |
| JSON 3.11.3 | f0e586ea0a0e204d018f91e57045fa3a0c676320f2ef6d723887ffbd9b308607 |
| CGAL 5.6.3 | 33d5009c21f2d3e03c96ec0d1b05069ca9c867511a37a3d60dc9d3e5b152aedd |
| GMP 6.3.0 | ad1e7d4a9830a014efbccfa5a9a9bb370bad2629f199fe7f222b7f1302cc306d |
| MPFR 3.1.6 | c0ab52566a12580ae70a13df82e3615159ee3dd07e29142e8de862fa0f8c33cc |
| OCCT 7.8.1 | 5431aa9e4624a02bcbee97f31c25bde3b4be2e23c3af16e1d3e5933f8fba66a3 |
| Manifold 3.2.1 | 4172102d29fe72f6a7ecba87af083db4ed810225869dfa8ef118cd93900a6f0d |
| PROJ 9.4.1 | bccb98384134a50819083e625ab3d2984a6257e6517f45a70b5ee526a048f8d1 |
| OpenCOLLADA 1.6.68 | d47030d8fca32edf9092c14459224178be35e9fe1565d436b8823102a93e8850 |
| libxml2 2.13.8 | 76a7a41fc51b386e5deab6082c8db8c79738cc5aa9e6a9e547fd341f212f2f34 |
| RocksDB 10.4.2 | 44dc58eb15c2ea632cada6d2a5c0ef73ab9f3dc5879be8df009c86ed01279b89 |
| Zstandard 1.5.7 | 0668daec2e310efa5ed1df3c55c964c2668c44d7fa87f49d4761f72b5da20149 |
| Qt 6.8.3 | 365a79b8d3f8a431e2995677bb4053f51254cef42651ea4318d5ff1054d12e3e |
| SWIG 4.2.1 | fe546dc3d748d132e4488bbace70271afc30e96b94ee6b1fa269fb61134e01fc |
| Python 3.12.1 | f6f6fafd2a069947415966c759cf02a27d7dd81d6dd04d95403ddcd00b0bd6db |
| PCRE 8.41 | eb7232bb551c7c547c9b060153bb0d00abcf34e375005c821426ca71e82dbb0e |

[Viewer CMake](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/src/ifcviewer/CMakeLists.txt)
also identifies prebuilt [wgpu-native v29.0.0.0](https://github.com/gfx-rs/wgpu-native/releases/tag/v29.0.0.0);
its transitive compiled dependency provenance requires review.

## Remaining release review

Official [LGPL-3.0](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/COPYING.LESSER)
and [GPL-3.0](https://github.com/IfcOpenShell/IfcOpenShell/blob/b5e509b223e1ab2c7eb4641211ea05209a2dfa3e/COPYING)
texts are identified. The exact wheel has 665 archive members,
including 80 shared-library-related paths, and no separately named
license/copying/notice/copyright files. The M63 isolated test package's
rvt-rs Apache notice is not evidence of complete Python/native
dependency notices or corresponding-source arrangements.

Before redistributing a repacked original or modified dependency:
establish complete corresponding source and third-party inventory,
including bundled native libraries, submodules and transitive compiled
components; record exact source revisions/hashes/build instructions and
applicable notices; review the actual distribution method with the
release owner; then separately qualify a deterministic versioned
build and dependency lock. A local install directly from the original
verified upstream artifacts avoids silently redistributing a modified
wheel but does not prove release qualification. This is engineering
evidence, not a legal opinion or permission to distribute.

M64 remains isolated research, existing release runtime unchanged,
no wheel/production configuration/deployment changed. No dependency
binary or source archive is included here.
