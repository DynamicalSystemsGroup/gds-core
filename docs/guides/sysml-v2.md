# SysML v2 interoperability

## Choose an integration path

| Goal | Start here |
|---|---|
| Run an experiment and test a requirement | [OpenSysML thermostat study](sysml-simulation.md) |
| Recover blocks, spaces and wires from a flat GDS export | [Import the structural view](#import-the-structural-view) |
| Inspect the exporter and its limitations | [Structural export](#structural-export) |

## Import the structural view

Use the [simulation guide prerequisites](sysml-simulation.md#run-the-experiment).
From the repository root, run the following command.

```bash
uv run --package gds-sysml python -m gds_sysml.structure \
    docs/examples/sysml/thermostat.sysml
```

The workspace package reads the adjacent mapping manifest and builds a
partial `GDSSpec`. The summary contains four blocks, four spaces and three
forward wires. The manifest supplies names and roles. OpenSysML resolves
the connection endpoints and payload types. Inspect the diagnostics for
missing feedback and state transitions before interpreting the graph.

## Structural export

The experimental `gds_interchange.sysml` exporter produces SysML text and
a mapping manifest. Its source is separate from the workspace importer.
The exporter remains unmerged development work. The downloadable artifacts
and validation evidence below are available for inspection, but generation
requires a development checkout containing the exporter. It is not part of the
published symbolic security releases.

`spec_to_sysml` accepts a flat registry of atomic blocks and explicit wire
mappings. It exports parts, forward ports, scalar payload definitions, and
forward connections. Its result contains `text` and `manifest_json()`.

Keep the `.sysml` file and manifest together. The manifest records source URI,
source revision, mapping version, source-to-target entries, and diagnostics for
omitted semantics. Third-party tools do not automatically interpret this
GDS-specific manifest.

The [thermostat example](../examples/sysml/README.md) includes downloadable
artifacts and a generation command. Its four parts and three forward connections
were accepted by the official Pilot on 2026-09-25, with zero errors and zero
diagnostics. The [validation evidence](../examples/sysml/validation/README.md)
records the versions, hashes, logs, and negative controls.

## How the tools fit together

| Tool or repository | Role alongside GDS | Integration status |
|---|---|---|
| GDS / `gds-interchange` | Generate a structural view and preserve mapping provenance | Experimental exporter exists |
| Official SysML v2 Pilot | Parse, resolve references, and validate SysML against matching libraries | Thermostat accepted by a pinned version |
| OpenSysML | An additional language implementation with validation, model inspection, execution, and client APIs | v0.13.0 tested with the structural import and selected scalar calculations |
| Flexo / MMS | Store engineering models in repositories with projects, branches, and revisions | Proposed GDS exchange target |
| SysML v2 Web Modeler | Edit and render models through a SysML v2 API-backed service | Proposed consumer; GDS exchange untested |
| Eclipse SysON | An alternative SysML v2 modeling environment | Import/export capabilities must be checked for a chosen release |

[OpenSysML](https://github.com/Open-MBEE/opensysml) provides a Go implementation,
language server, REPL, runtime, and programmatic clients. Its execution support
creates overlap with GDS analysis, but equivalent results require explicit
behavioral mappings and tests. Acceptance by the Pilot does not establish
acceptance by OpenSysML.

[SysML v2 Web Modeler](https://github.com/Open-MBEE/sysmlv2-web-modeler) provides
text editing and model rendering against a repository API.
[Eclipse SysON](https://projects.eclipse.org/projects/modeling.syson) provides
web-based modeling. They are possible ways to inspect or edit an exchanged
architecture; neither has been tested with this GDS export.

A possible workflow is:

```mermaid
flowchart LR
    G["GDS specification"] --> E["SysML text + mapping manifest"]
    E --> P["Pilot validation: thermostat tested"]
    E --> O["OpenSysML validation and inspection"]
    P -.-> R["Versioned model repository: proposed"]
    O -.-> R
    R -.-> V["Engineering editor and views: proposed"]
```

Dashed connections describe proposed integrations. The manifest must remain
associated with the source snapshot even when a repository stores the SysML
elements separately from the original text.

## Boundaries that matter

- **Behavior:** forward connectivity does not specify scheduling or state
  updates. Backward feedback and temporal wiring are omitted with diagnostics.
  GDS roles and execution contracts are not executable SysML behavior.
- **Types:** built-in scalar payloads are supported. Units, constraints, custom
  payload types, and IEEE floating-point semantics are not preserved by this
  projection.
- **Composition:** only flat atomic-block registries are accepted. Hierarchical
  composition and reusable definition/usage mappings need further design.
- **Identity:** generated identifiers are snapshot-local. They are not stable
  repository element identities, so edits cannot yet be reliably synchronized.
- **Direction:** the importer supports the flat GDS projection. General round-trip
  editing and API synchronization remain untested.

OpenSysML documents repository comparison and synchronization through its
[CLI](https://opensysml.org/reference/cli/). These operate on element identities;
transport support alone does not solve GDS identity or semantic mapping.
The [SysML v2 API reference implementation](https://github.com/Systems-Modeling/SysML-v2-API-Services)
is a separate integration boundary from the textual language.

## Remaining work

Test repository identity and revision handling on an isolated branch before
attempting synchronization. Preserve the original source, manifest and
validation evidence. Additional executable models need explicit units,
time contracts and comparisons with independent reference calculations.

The [comparison study](../research/sysml-v2-overlap.md) explains the underlying
mapping choices. Use the existing [OWL bridge](../owl/index.md) when RDF,
SHACL, or SPARQL is the required interface; RDF output by itself does not
establish SysML v2 API compatibility.
