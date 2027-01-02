# Research patch attribution and licensing

The isolated research patch in this directory targets
`ifcopenshell/validate.py` from the exact **IfcOpenShell 0.9.0.post1**
Linux Python 3.12 wheel. The original file states:

> Copyright (C) 2021 Thomas Krijnen <thomas@aecgeeks.com>

IfcOpenShell is licensed under the GNU Lesser General Public License,
version 3 or (at the recipient's option) any later version. Wheel metadata
states `LGPL-3.0-or-later`. The included patch and its code additions
modifying that file, created 2027-01-02, are provided under those same terms.
The generated candidate retains the upstream header unchanged. License
texts are included in `COPYING.LESSER` and `COPYING`; the upstream
source repository is <https://github.com/IfcOpenShell/IfcOpenShell>.

Exact input wheel SHA-256:
`39fb69217fca787264ada575e10b46b2c038c96f85810bc5275b6b505fa91f7e`.
Exact original validator source SHA-256:
`9b05409415c849308d0c244a1fa5b36791f67ec7eb72e1a3dd10089e6755a19d`.
Candidate SHA-256:
`02fa90d919da7ebd2b39cddb9b86f9aa971a50be1292b3f1f060a3635cfac139`.
Only the small source patch, generator and evidence are offered here;
no wheel, modified binary, complete generated third-party module or
working environment is distributed. Do not distribute a patched worker
until its dependency provenance, corresponding source/notices, dependency
hashes, worker execution and release acceptance have been independently
reviewed. This is not an approval to deploy or change default admission.
