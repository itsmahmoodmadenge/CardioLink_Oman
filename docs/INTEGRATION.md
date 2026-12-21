# CardioLink Oman: Multi-vendor Integration and Interoperability

Version 0.1 · 2026-12-21

## 1. Current status (truthful)

| Manufacturer | Integration status | Data path available today |
|---|---|---|
| Abbott | **PENDING**, no official integration | Manual PDF upload, structured import (Phase 2) |
| Medtronic | **PENDING**, no official integration | Manual PDF upload, structured import (Phase 2) |
| Boston Scientific | **PENDING**, no official integration | Manual PDF upload, structured import (Phase 2) |
| BIOTRONIK | **PENDING**, no official integration | Manual PDF upload, structured import (Phase 2) |

No API capability of any manufacturer is assumed. Each will be documented only from official documentation received under agreement. Prohibited at all times: scraping, reverse engineering, sharing clinic portal credentials, or any unofficial access.

## 2. Adapter architecture (Phase 3)

```python
class VendorAdapter(Protocol):
    manufacturer_code: str
    def capabilities(self) -> AdapterCapabilities: ...           # declared, versioned
    def fetch_reports(self, since: datetime) -> Iterable[RawReport]: ...   # only if capability
    def connection_status(self, device_ref: str) -> ConnectionStatus: ...  # only if capability
    def parse(self, raw: RawReport) -> ParsedReport: ...          # verbatim codes + units
    def map_measurements(self, parsed: ParsedReport) -> list[MappedMeasurement]: ...
    def map_events(self, parsed: ParsedReport) -> list[MappedEvent]: ...
    def validate(self, parsed: ParsedReport) -> ValidationResult: ...
```

```python
@dataclass(frozen=True)
class AdapterCapabilities:
    status: Literal["pending", "mock", "authorized_testing", "active", "suspended"]
    data_ingestion: bool
    report_retrieval: bool          # False until officially supported
    connection_status: bool         # False until officially supported
    event_mapping: bool
    measurement_mapping: bool
    source_metadata: bool
    authorization_ref: str | None   # contract/agreement id; required for 'active'
    documentation_ref: str | None   # official spec version used
```

Concrete classes: `AbbottAdapter`, `MedtronicAdapter`, `BostonScientificAdapter`, `BiotronikAdapter`. Until authorized, each is a **mock** that returns synthetic data with `is_demo=True` and `status="mock"`, and every capability that depends on vendor systems is `False`.

Generic adapters that are vendor-neutral and can be built first:
- `ManualPdfAdapter`: stores the document, extracts nothing automatically; staff enter or confirm key values.
- `StructuredImportAdapter`: CSV/JSON in a CardioLink-defined template, dry-run validation report, then human confirmation.
- `IdcoHl7Adapter` (evaluation): HL7 v2 ORU^R01 per IHE PCD IDCO, if a hospital or vendor system can emit it under agreement.
- `SyntheticAdapter`: DEMO generator for development and testing.

`integration_connections` gates everything: a connection cannot be set to `active` without `authorization_ref`, and credentials live only in the secrets manager (`credentials_secret_ref`).

## 3. Standards evaluation

| Standard | Fit | Decision |
|---|---|---|
| **IEEE 11073-10103 IDC nomenclature** (`MDC_IDC_*` terms) | Vendor-neutral vocabulary for CIED observations (battery, lead impedance, sensing, thresholds, pacing %, episodes) | Use as the **canonical code system** for `canonical_code` where a term exists |
| **IHE PCD IDCO** | Established profile for CIED interrogation data (HL7 v2 ORU^R01 carrying IDC terms) | Support as an inbound format once a source is authorized |
| **HL7 FHIR R4** | Modern REST resources (Patient, Device, Observation, DiagnosticReport, Provenance) | Model internal entities so they map cleanly; offer a read-only FHIR façade in Phase 3 |
| **HL7 CardX-CIED IG** (FHIR, ballot 2025Sep, `hl7.fhir.uv.cardx-cied`) | FHIR profiles for CIED device observations using the IDC code system | Track and align our FHIR façade with it; it is a ballot-stage guide, so re-check status before relying on it |

References: https://hl7.org/fhir/uv/cardx-cied/2025Sep/ and https://build.fhir.org/ig/HL7/CardX-CIED/en/

## 4. Canonical model and mapping rules
1. **Store the source verbatim first.** `source_code_system`, `source_code`, `source_label`, `source_value`, `source_unit`, `source_timestamp`, plus `received_at`, `source_system`, parser name/version and content hash.
2. **Map only with a reviewed rule.** `canonical_code`, `value_numeric`, `unit_ucum` are filled by a mapping table entry with a `mapping_version`. No mapping rule → canonical fields stay null and the UI shows the source value.
3. **No equivalence by name.** Two vendors' similarly named measurements are not assumed to be the same thing (for example, impedance measured with different pulse settings or different reporting windows, or "AF burden" defined over different windows). Each mapping row records the vendor definition and the reviewer.
4. **Units.** Convert to UCUM only when the conversion is exact; always keep the original.
5. **Time.** Keep the device/source timestamp and its stated timezone; never replace it with receipt time.
6. **Mapping documentation.** Every mapping is a row in a versioned mapping file under `backend/app/integrations/mappings/` (Phase 3) with: vendor, vendor code, vendor definition source, canonical code, unit conversion, reviewer, date, rationale.

## 5. Synthetic data rules
- All synthetic reports, measurements and events carry `is_demo=true`, `source_type='synthetic'`, `source_system='cardiolink-synthetic'`.
- The UI shows a DEMO banner on any screen containing DEMO data.
- Synthetic data is generated from documented distributions, never copied from real reports.
