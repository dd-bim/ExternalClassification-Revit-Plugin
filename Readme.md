# External Classification

External Classification is a pyRevit extension for assigning bSDD classes and their properties to Revit elements and exporting that information to IFC. It can use the buildingSMART Data Dictionary (bSDD) or another dictionary whose API follows the bSDD REST API structure.

## Features

- Search dictionary classes by name or code.
- Review a selected class's profile, properties, and relations before assigning it.
- Assign classifications to the current selection or to every instance of the selected Revit types.
- Store multiple classifications on an element, using up to five dictionaries in one project.
- Edit and remove saved class property values in the classification window.
- Export classification references and property values to IFC.
- Export a class as a flat reference or include its parent hierarchy.
- Use available bSDD IFC entity names for Revit's IFC export overrides.

## Requirements and compatibility

- Revit 2024 or newer
- pyRevit 4.8 or newer
- Internet access to the configured dictionary API

The extension has been tested with Revit 2025. IFC 4 or newer is recommended. IFC 2x3 is also supported, although some dictionary information may not be represented in the output.

Saved and built-in IFC export profiles are offered when the Revit IFC exporter is available. If no profiles can be loaded, the extension uses default IFC 4 options.

## Installation

1. Install pyRevit if it is not already installed. See the [official installation guide](https://pyrevitlabs.notion.site/Install-pyRevit-98ca4359920a42c3af5c12a7c99a196d) and [pyRevit releases](https://github.com/pyrevitlabs/pyRevit/releases).
2. Download or clone this repository.
3. Copy `ExternalClassification.extension` into a pyRevit extensions folder.
4. Restart Revit or reload pyRevit.

For a default Windows pyRevit installation, the folder is usually:

```text
%APPDATA%\pyRevit-Master\extensions
```

For example:

```text
C:\Users\<username>\AppData\Roaming\pyRevit-Master\extensions
```

The extension folder can also be installed in a custom path configured in pyRevit.

## Quick start

1. Open a Revit project and select the element or elements to classify.
2. Open **Set URL** if you need a custom API. The default is `https://api.bsdd.buildingsmart.org`.
3. Open **Add Classification**, choose a dictionary, and search for a class by name or code.
4. Select a search result to inspect its profile, relations, and properties, then assign it to the selection.
5. If required, enter property values. Select **Classify all instances of the selected types** to apply the classification and values to matching Revit type instances throughout the model.
6. Open **Export IFC**, choose an IFC export profile and classification mode, continue, and choose an output file.

## Commands

### Set URL

Sets the base URL for the dictionary API. The value is stored in the active Revit project and is shared with other users of that project. Use **Reset to bSDD** to restore the default endpoint.

Enter the API base URL, not a specific class or relations endpoint. For example:

```text
https://api.bsdd.buildingsmart.org
```

### Add Classification

Choose a dictionary and search its classes. Selecting a result displays the available class profile, relations, and properties in the window. Assign the selected class to the current Revit selection. The option **Classify all instances of the selected types** also applies it to all model instances that share the selected elements' Revit types.

Property values can be entered or edited in the classification window. Removing a classification also removes its saved property values.

Up to five dictionaries can be used in a project. An element can have classifications from multiple dictionaries.

### Export IFC

Choose an available built-in or saved IFC export profile, then choose a classification mode:

- **Flat (lightweight):** export the selected class reference.
- **Hierarchical (full):** export the selected class and its available parent classes.

The extension writes classification references and supported class property values into the IFC output. When IFC entity names are available for a class, they can also be written to Revit's `IfcExportAs` and `IfcExportType` parameters. Elements without the required built-in IFC override parameters are skipped with a warning.

## Data storage

The API URL and classification data are stored in the Revit project. Classifications and their property values are associated with model elements, so they remain with the project when it is saved. IFC export codes also use Revit shared parameters where required by the IFC exporter.

## Troubleshooting

- **The extension does not appear:** confirm that `ExternalClassification.extension` is in a pyRevit extensions folder, then restart Revit or reload pyRevit.
- **Dictionaries or classes do not load:** check internet access and the API base URL. For a custom endpoint, verify that it supports the bSDD REST API structure.
- **The API reports HTTP 429:** the service is limiting requests. The extension retries automatically; wait briefly before repeating searches.
- **Classifications are missing from the IFC:** confirm that the elements were classified and that the expected IFC profile and classification mode were selected. Check the export messages for skipped elements.
- **IFC entity overrides are missing:** those overrides are only written when an IFC entity mapping is available and the element supports the required IFC parameters. Classification references can still be exported without an entity override.

## AI declaration

This project was developed with AI-assisted tools, including GitHub Copilot and Claude Sonnet.

## License

See [LICENSE](LICENSE).
