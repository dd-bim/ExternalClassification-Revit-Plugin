# Development

This project is a pyRevit extension for Revit 2024 and newer.

## Key files

- `revit_compat.py` handles version checks and shared parameter paths.
- `shared_text_utils.py` contains string and IFC escaping helpers.
- `01_SetURL.pushbutton` stores the API endpoint used by the extension.
- `02_AddClassification.pushbutton` manages classification and properties.
- `04_ClassifyWithRelations.pushbutton` is a test copy with a class list, class profile, editable IFC-class dropdown filter, paginated class relations, and selectable IFC mappings.
- `03_ExportIFC.pushbutton` handles IFC export and writes selected IFC entities and predefined types to Revit's built-in IFC export parameters. `ClassificationCode` remains a shared instance parameter. Elements without the built-in IFC override parameters are skipped with a warning; other mapping errors keep successful values, restore failed element values where possible, and cancel export.

## Local setup

1. Clone the repository.
2. Copy or link `ExternalClassification.extension` into the `C:\Users\[username]\%APPDATA%\Roaming\pyRevit-Master\extensions` folder.
3. Start Revit 2024 or newer.

