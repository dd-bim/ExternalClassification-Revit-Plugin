# Development

This project is a pyRevit extension for Revit 2024 and newer.

## Key files

- `revit_compat.py` handles version checks and shared parameter paths.
- `shared_text_utils.py` contains string and IFC escaping helpers.
- `01_SetURL.pushbutton` stores the API endpoint used by the extension.
- `02_AddClassification.pushbutton` provides class search, paginated background loading for large dictionaries with hierarchy reconstructed from `ParentClassCode`, class profiles, paginated relations, selectable IFC mappings, and an inline property editor beside the class profile. IFC mappings come only from bSDD `relatedIfcEntityNames`; non-IFC `HasReference` relations remain visible in the relations list. Its fixed Overview + Properties split view shows stored values for the selected classification; edit values directly in their fields, and removing the classification also removes its saved properties. Text fields show their data type and value fields show available units. Selected property values are saved with the classification; no separate property dialog is opened. Its "Classify all instances of the selected types" option applies the classification and property values to every model instance sharing the selected elements' Revit type. API requests allow up to 60 seconds per request, and class-detail requests allow 30 seconds. Requests are serialized with a 250 ms minimum interval; HTTP 429 responses are retried up to three times, honoring `Retry-After` or using exponential backoff. Empty class-detail responses are not cached so they can be retried by selecting the class again.
- `03_ExportIFC.pushbutton` handles IFC export and writes selected IFC entities and predefined types to Revit's built-in IFC export parameters. Combined bSDD names such as `IfcEarthworksFillBACKFILL` are split at the CamelCase-to-uppercase boundary into `IfcExportAs` and `IfcExportType`; existing stored mappings receive the same normalization during export. `ClassificationCode` remains a shared instance parameter. Elements without the built-in IFC override parameters are skipped with a warning; other mapping errors keep successful values, restore failed element values where possible, and cancel export.
- IFC names from bSDD `relatedIfcEntityNames` are stored without requiring an IFC mapping class URI. When a name contains a CamelCase-to-uppercase boundary, the uppercase suffix is written to `IfcExportType`; previously stored combined names are split during export as well.
- The last successfully loaded catalog class list and dictionary list are cached locally under `%LOCALAPPDATA%\ExternalClassification` for 24 hours; reopening the classifier restores that catalog and list without re-fetching them. API JSON responses and cache text preserve valid UTF-8 sequences while decoding invalid bytes as Windows-1252/Latin-1. Cache format version 3 invalidates entries produced by earlier encoding logic.

## Local setup

1. Clone the repository.
2. Copy or link `ExternalClassification.extension` into the `C:\Users\[username]\%APPDATA%\Roaming\pyRevit-Master\extensions` folder.
3. Start Revit 2024 or newer.

