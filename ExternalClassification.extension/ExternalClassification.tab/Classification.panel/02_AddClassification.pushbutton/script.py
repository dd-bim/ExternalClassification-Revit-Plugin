# -*- coding: utf-8 -*-
__title__ = "Classify\nwith Relations"
__doc__ = "Test external classification with class relations"

from pyrevit import forms
import properties_editor as pe
import properties_editor_dialog as ped
import threading
import shared_text_utils as text_utils


def main():
    import clr
    clr.AddReference('System')
    import System
    import os
    import sys
    import json as _json

    # Version compatibility check
    try:
        parent_dir = os.path.dirname(os.path.dirname(__file__))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        import revit_compat as _compat_check
        if not _compat_check.ensure_revit_version():
            return  # User cancelled or incompatible version
    except Exception:
        # If compat check fails, continue anyway (backward compatibility)
        pass

    from Autodesk.Revit.DB import Transaction, FilteredElementCollector, CategoryType, ElementId, BuiltInCategory
    from Autodesk.Revit.UI.Selection import ObjectType
    from Autodesk.Revit.Exceptions import OperationCanceledException
    from Autodesk.Revit.DB.ExtensibleStorage import (
        Schema, SchemaBuilder, Entity, AccessLevel
    )

    doc   = __revit__.ActiveUIDocument.Document
    uidoc = __revit__.ActiveUIDocument

    _URL_SCHEMA_GUID_STR = "12345678-1234-1234-1234-1234567890ab"
    _URL_FIELD           = "APIUrl"
    _CLS_SCHEMA_GUID_STR = "ABCDEF12-3456-7890-ABCD-EF1234567890"
    _CLS_SCHEMA_NAME     = "ExternalClassification"
    _CLS_MULTI_SCHEMA_GUID_STR = "ABCDEF12-3456-7890-ABCD-EF1234567891"
    _CLS_MULTI_SCHEMA_NAME     = "ExternalClassificationMulti"
    _IFC_MAPPING_SCHEMA_GUID_STR = "ABCDEF12-3456-7890-ABCD-EF1234567892"
    _IFC_MAPPING_SCHEMA_NAME     = "ExternalClassificationIfcMapping"

    def normalize_text(value):
        return (value or "").strip().lower()

    safe_unicode = text_utils.safe_unicode
    safe_query_value = text_utils.safe_query_value
    decode_escaped_text = text_utils.decode_escaped_text

    def api_value(data, key, default=None):
        if not isinstance(data, dict):
            return default
        if key in data:
            return data[key]
        target = key.lower()
        for existing_key, value in data.items():
            if safe_unicode(existing_key).lower() == target:
                return value
        return default

    def safe_json_dumps(obj):
        def normalize(item):
            if item is None:
                return None
            if isinstance(item, (bool, int, long, float)):
                return item
            if isinstance(item, (unicode, str)):
                return safe_unicode(item)
            if isinstance(item, list):
                return [normalize(x) for x in item]
            if isinstance(item, tuple):
                return [normalize(x) for x in item]
            if isinstance(item, dict):
                result = {}
                for key, value in item.items():
                    result[safe_unicode(key)] = normalize(value)
                return result
            return safe_unicode(item)

        return _json.dumps(normalize(obj), ensure_ascii=False)

    def get_stored_url():
        schema = Schema.Lookup(System.Guid(_URL_SCHEMA_GUID_STR))
        if schema:
            entity = doc.ProjectInformation.GetEntity(schema)
            if entity.IsValid():
                field = schema.GetField(_URL_FIELD)
                stored = entity.Get[System.String](field)
                if stored:
                    return stored
        # Fallback to default API if nothing stored
        return "https://api.bsdd.buildingsmart.org"

    def get_or_create_cls_schema():
        guid = System.Guid(_CLS_SCHEMA_GUID_STR)
        schema = Schema.Lookup(guid)
        if schema:
            return schema
        sb = SchemaBuilder(guid)
        sb.SetSchemaName(_CLS_SCHEMA_NAME)
        sb.SetReadAccessLevel(AccessLevel.Public)
        sb.SetWriteAccessLevel(AccessLevel.Public)
        for fname in ("Code", "Name", "ClassUri", "DictionaryName", "DictionaryUri"):
            sb.AddSimpleField(fname, System.String)
        return sb.Finish()

    def get_or_create_cls_multi_schema():
        guid = System.Guid(_CLS_MULTI_SCHEMA_GUID_STR)
        schema = Schema.Lookup(guid)
        if schema:
            return schema
        sb = SchemaBuilder(guid)
        sb.SetSchemaName(_CLS_MULTI_SCHEMA_NAME)
        sb.SetReadAccessLevel(AccessLevel.Public)
        sb.SetWriteAccessLevel(AccessLevel.Public)
        sb.AddSimpleField("ItemsJson", System.String)
        return sb.Finish()

    def get_or_create_ifc_mapping_schema():
        guid = System.Guid(_IFC_MAPPING_SCHEMA_GUID_STR)
        schema = Schema.Lookup(guid)
        if schema:
            return schema
        sb = SchemaBuilder(guid)
        sb.SetSchemaName(_IFC_MAPPING_SCHEMA_NAME)
        sb.SetReadAccessLevel(AccessLevel.Public)
        sb.SetWriteAccessLevel(AccessLevel.Public)
        sb.AddSimpleField("ItemsJson", System.String)
        return sb.Finish()

    def load_element_classifications(elem, legacy_schema=None, legacy_fields=None, multi_schema=None, multi_items_field=None):
        items = []

        try:
            if multi_schema and multi_items_field:
                ment = elem.GetEntity(multi_schema)
                if ment and ment.IsValid():
                    raw = ment.Get[System.String](multi_items_field) or ""
                    if raw.strip():
                        payload = _json.loads(raw)
                        if isinstance(payload, list):
                            for p in payload:
                                if not isinstance(p, dict):
                                    continue
                                items.append({
                                    "code": safe_unicode(p.get("code") or "").strip(),
                                    "name": safe_unicode(p.get("name") or "").strip(),
                                    "class_uri": safe_unicode(p.get("class_uri") or "").strip(),
                                    "dict_name": safe_unicode(p.get("dict_name") or "").strip(),
                                    "dict_uri": safe_unicode(p.get("dict_uri") or "").strip(),
                                    "parent_class_uri": safe_unicode(p.get("parent_class_uri") or "").strip(),
                                    "parent_class_code": safe_unicode(p.get("parent_class_code") or "").strip(),
                                    "parent_class_name": safe_unicode(p.get("parent_class_name") or "").strip(),
                                    "ancestor_classes": list(p.get("ancestor_classes") or []) if isinstance(p.get("ancestor_classes"), list) else [],
                                })
        except Exception:
            items = []

        if items:
            return items

        try:
            if legacy_schema and legacy_fields:
                ent = elem.GetEntity(legacy_schema)
                if ent and ent.IsValid():
                    code = ent.Get[System.String](legacy_fields["Code"]) or ""
                    if code:
                        items.append({
                            "code": safe_unicode(code),
                            "name": safe_unicode(ent.Get[System.String](legacy_fields["Name"]) or ""),
                            "class_uri": safe_unicode(ent.Get[System.String](legacy_fields["ClassUri"]) or ""),
                            "dict_name": safe_unicode(ent.Get[System.String](legacy_fields["DictionaryName"]) or ""),
                            "dict_uri": safe_unicode(ent.Get[System.String](legacy_fields["DictionaryUri"]) or ""),
                            "parent_class_uri": "",
                            "parent_class_code": "",
                            "parent_class_name": "",
                            "ancestor_classes": [],
                        })
        except Exception:
            pass

        return items

    def store_element_classifications(elem, items, legacy_schema=None, legacy_fields=None, multi_schema=None, multi_items_field=None):
        clean_items = []
        seen = set()
        for it in items:
            d_name = safe_unicode(it.get("dict_name") or "").strip()
            d_uri = safe_unicode(it.get("dict_uri") or "").strip()
            code = safe_unicode(it.get("code") or "").strip()
            name = safe_unicode(it.get("name") or "").strip()
            class_uri = safe_unicode(it.get("class_uri") or "").strip()
            parent_class_uri = safe_unicode(it.get("parent_class_uri") or "").strip()
            parent_class_code = safe_unicode(it.get("parent_class_code") or "").strip()
            parent_class_name = safe_unicode(it.get("parent_class_name") or "").strip()
            raw_ancestors = it.get("ancestor_classes") or []
            ancestor_classes = []
            if isinstance(raw_ancestors, list):
                for ancestor in raw_ancestors:
                    if not isinstance(ancestor, dict):
                        continue
                    ancestor_classes.append({
                        "uri": safe_unicode(ancestor.get("uri") or "").strip(),
                        "code": safe_unicode(ancestor.get("code") or "").strip(),
                        "name": safe_unicode(ancestor.get("name") or "").strip(),
                    })
            if not code or not d_name:
                continue
            key = (normalize_text(d_name), normalize_text(d_uri), normalize_text(code), normalize_text(name), normalize_text(class_uri))
            if key in seen:
                continue
            seen.add(key)
            clean_items.append({
                "code": code,
                "name": name,
                "class_uri": class_uri,
                "dict_name": d_name,
                "dict_uri": d_uri,
                "parent_class_uri": parent_class_uri,
                "parent_class_code": parent_class_code,
                "parent_class_name": parent_class_name,
                "ancestor_classes": ancestor_classes,
            })

        if multi_schema and multi_items_field:
            ment = Entity(multi_schema)
            ment.Set[System.String](multi_items_field, safe_json_dumps(clean_items))
            elem.SetEntity(ment)

        # Keep legacy schema in sync with the newest entry for backward compatibility.
        if legacy_schema and legacy_fields and clean_items:
            latest = clean_items[-1]
            ent = Entity(legacy_schema)
            ent.Set[System.String](legacy_fields["Code"], latest.get("code") or "")
            ent.Set[System.String](legacy_fields["Name"], latest.get("name") or "")
            ent.Set[System.String](legacy_fields["ClassUri"], latest.get("class_uri") or "")
            ent.Set[System.String](legacy_fields["DictionaryName"], latest.get("dict_name") or "")
            ent.Set[System.String](legacy_fields["DictionaryUri"], latest.get("dict_uri") or "")
            elem.SetEntity(ent)

    def load_element_ifc_mappings(elem, schema, items_field):
        if not schema or not items_field:
            return []
        entity = elem.GetEntity(schema)
        if not entity or not entity.IsValid():
            return []
        raw = entity.Get[System.String](items_field) or ""
        if not raw.strip():
            return []
        payload = _json.loads(raw)
        if not isinstance(payload, list):
            return []
        mappings = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            mappings.append({
                "source_class_uri": safe_unicode(item.get("source_class_uri") or "").strip(),
                "dict_name": safe_unicode(item.get("dict_name") or "").strip(),
                "dict_uri": safe_unicode(item.get("dict_uri") or "").strip(),
                "code": safe_unicode(item.get("code") or "").strip(),
                "name": safe_unicode(item.get("name") or "").strip(),
                "class_uri": safe_unicode(item.get("class_uri") or "").strip(),
            })
        return mappings

    def store_element_ifc_mappings(elem, mappings, schema, items_field):
        if not schema or not items_field:
            return
        entity = Entity(schema)
        entity.Set[System.String](items_field, safe_json_dumps(mappings))
        elem.SetEntity(entity)

    def is_camera_element(elem):
        """Return True for Revit camera elements (3D view cameras)."""
        try:
            cat = elem.Category
            if not cat:
                return False
            return cat.Id.IntegerValue == int(BuiltInCategory.OST_Cameras)
        except Exception:
            return False

    def apply_classification_to_elements(element_ids, cls_data, dict_data, ifc_mapping=None):
        dict_name = (dict_data or {}).get("name", "")
        dict_uri  = (dict_data or {}).get("uri", "")
        code      = safe_unicode((cls_data or {}).get("code", (cls_data or {}).get("referenceCode", "")))
        name      = safe_unicode((cls_data or {}).get("name", ""))
        class_uri = safe_unicode((cls_data or {}).get("classUri", (cls_data or {}).get("uri", "")))
        parent_class_uri = safe_unicode((cls_data or {}).get("_parentClassUri", (cls_data or {}).get("parentClassUri", "")))
        parent_class_code = safe_unicode((cls_data or {}).get("_parentClassCode", (cls_data or {}).get("parentClassCode", "")))
        parent_class_name = safe_unicode((cls_data or {}).get("_parentClassName", (cls_data or {}).get("parentClassName", "")))
        ancestor_classes = list((cls_data or {}).get("_ancestorClasses", []) or [])
        dict_name = safe_unicode(dict_name)
        dict_uri  = safe_unicode(dict_uri)
        mapping_record = None
        if isinstance(ifc_mapping, dict):
            mapping_record = {
                "source_class_uri": class_uri,
                "dict_name": safe_unicode(ifc_mapping.get("dict_name") or "").strip(),
                "dict_uri": safe_unicode(ifc_mapping.get("dict_uri") or "").strip(),
                "code": safe_unicode(ifc_mapping.get("code") or "").strip(),
                "name": safe_unicode(ifc_mapping.get("name") or "").strip(),
                "class_uri": safe_unicode(ifc_mapping.get("class_uri") or "").strip(),
            }
            if not mapping_record["source_class_uri"] or not mapping_record["code"]:
                mapping_record = None

        elems = []
        for eid in element_ids:
            try:
                elem = doc.GetElement(eid)
                if elem and elem.IsValidObject:
                    if is_camera_element(elem):
                        continue
                    elems.append(elem)
            except Exception:
                pass

        success, errors = 0, 0
        legacy_schema = get_or_create_cls_schema()
        legacy_fields = {
            "Code": legacy_schema.GetField("Code"),
            "Name": legacy_schema.GetField("Name"),
            "ClassUri": legacy_schema.GetField("ClassUri"),
            "DictionaryName": legacy_schema.GetField("DictionaryName"),
            "DictionaryUri": legacy_schema.GetField("DictionaryUri"),
        }
        multi_schema = get_or_create_cls_multi_schema()
        multi_items_field = multi_schema.GetField("ItemsJson") if multi_schema else None
        mapping_schema = Schema.Lookup(System.Guid(_IFC_MAPPING_SCHEMA_GUID_STR))
        if mapping_record:
            mapping_schema = get_or_create_ifc_mapping_schema()
        mapping_items_field = mapping_schema.GetField("ItemsJson") if mapping_schema else None

        target_dict_uri_norm = normalize_text(dict_uri)
        target_dict_name_norm = normalize_text(dict_name)

        def same_class(item):
            item_class_uri = normalize_text(item.get("class_uri", ""))
            if class_uri and item_class_uri:
                return item_class_uri == normalize_text(class_uri)
            return (
                normalize_text(item.get("dict_uri", "")) == target_dict_uri_norm and
                normalize_text(item.get("dict_name", "")) == target_dict_name_norm and
                normalize_text(item.get("code", "")) == normalize_text(code) and
                normalize_text(item.get("name", "")) == normalize_text(name)
            )

        tx_write = Transaction(doc, "Set External Classification")
        try:
            tx_write.Start()
            for elem in elems:
                try:
                    existing = load_element_classifications(
                        elem,
                        legacy_schema=legacy_schema,
                        legacy_fields=legacy_fields,
                        multi_schema=multi_schema,
                        multi_items_field=multi_items_field
                    )
                    merged = [it for it in existing if not same_class(it)]
                    merged.append({
                        "code": code or "",
                        "name": name or "",
                        "class_uri": class_uri or "",
                        "dict_name": dict_name or "",
                        "dict_uri": dict_uri or "",
                        "parent_class_uri": parent_class_uri or "",
                        "parent_class_code": parent_class_code or "",
                        "parent_class_name": parent_class_name or "",
                        "ancestor_classes": ancestor_classes,
                    })
                    store_element_classifications(
                        elem,
                        merged,
                        legacy_schema=legacy_schema,
                        legacy_fields=legacy_fields,
                        multi_schema=multi_schema,
                        multi_items_field=multi_items_field
                    )
                    if mapping_schema and mapping_items_field and class_uri:
                        existing_mappings = load_element_ifc_mappings(
                            elem, mapping_schema, mapping_items_field
                        )
                        updated_mappings = [
                            item for item in existing_mappings
                            if normalize_text(item.get("source_class_uri")) != normalize_text(class_uri)
                        ]
                        if mapping_record:
                            updated_mappings.append(mapping_record)
                        store_element_ifc_mappings(
                            elem, updated_mappings, mapping_schema, mapping_items_field
                        )
                    success += 1
                except Exception:
                    errors += 1
            tx_write.Commit()
            return success, errors, None
        except Exception as tx_ex:
            try:
                tx_write.RollBack()
            except Exception:
                pass
            return success, errors, tx_ex

    url = get_stored_url()
    # url now always has a value (default or stored)

    class OverviewItem(object):
        def __init__(self, elem, classification_item=None, show_element_data=True):
            self.element_id = elem.Id
            has_classification = classification_item is not None
            self.is_classified_str = "True" if has_classification else "False"
            if has_classification and show_element_data:
                self.status = u"\u2713"
            elif has_classification:
                self.status = u"\u21B3"
            else:
                self.status = u"\u25cb"

            cat = elem.Category
            self.category = (cat.Name if cat else "") if show_element_data else ""
            try:
                base_name = elem.Name or str(elem.Id.IntegerValue)
            except Exception:
                base_name = str(elem.Id.IntegerValue)
            self.elem_name = base_name if show_element_data else ""

            self.classifications = ""
            self.classification_dict_name = ""
            self.classification_dict_uri = ""
            self.classification_code = ""
            self.classification_name = ""
            self.classification_uri = ""

            if has_classification:
                d_name = classification_item.get("dict_name", "") or "(dictionary)"
                d_uri = classification_item.get("dict_uri", "") or ""
                c_code = classification_item.get("code", "") or "(code)"
                c_name = classification_item.get("name", "") or ""
                c_uri = classification_item.get("class_uri", "") or ""

                if c_name:
                    self.classifications = u"{}: {} ({})".format(d_name, c_code, c_name)
                else:
                    self.classifications = u"{}: {}".format(d_name, c_code)

                self.classification_dict_name = d_name if d_name != "(dictionary)" else ""
                self.classification_dict_uri = d_uri
                self.classification_code = c_code if c_code != "(code)" else ""
                self.classification_name = c_name
                self.classification_uri = c_uri

    # Cache dictionary and class responses for the current command session
    # to avoid repeated API calls when the dialog is reopened.
    session_cache = {
        "dicts": None,
        "classes_by_uri": {},
        "class_details_by_key": {},
        "class_profile_details_by_uri": {},
        "no_properties_keys": set(),
        "class_relations_by_uri": {},
        "relations_inflight_uris": set(),
    }

    def _extract_class_detail_candidate(payload_obj):
        if isinstance(payload_obj, dict):
            cps = api_value(payload_obj, "classProperties", []) or []
            if isinstance(cps, list):
                candidate = dict(payload_obj)
                candidate["classProperties"] = cps
                return candidate

            classes = api_value(payload_obj, "classes", []) or []
            if isinstance(classes, list):
                for c in classes:
                    if isinstance(c, dict) and isinstance(api_value(c, "classProperties", []), list):
                        candidate = dict(c)
                        candidate["classProperties"] = api_value(c, "classProperties", []) or []
                        return candidate

        if isinstance(payload_obj, list):
            for c in payload_obj:
                if isinstance(c, dict) and isinstance(api_value(c, "classProperties", []), list):
                    candidate = dict(c)
                    candidate["classProperties"] = api_value(c, "classProperties", []) or []
                    return candidate
        return None

    def _query_class_detail_payload(class_uri, dict_uri, timeout_sec=8):
        import urllib2 as _ul
        import urllib as _ulbase
        import json as _json

        endpoints = [
            url.rstrip("/") + "/api/Class/v1",
            url.rstrip("/") + "/api/Class/v1/",
        ]

        attempts = []
        p1 = {"Uri": class_uri, "IncludeClassProperties": "true"}
        if dict_uri:
            p1["DictionaryUri"] = dict_uri
        attempts.append(p1)
        attempts.append({"Uri": class_uri, "IncludeClassProperties": "true"})
        attempts.append({"ClassUri": class_uri, "IncludeClassProperties": "true"})

        best_payload = None
        best_count = 0
        saw_explicit_empty = False

        for endpoint in endpoints:
            for params in attempts:
                try:
                    safe = {}
                    for k, v in params.items():
                        safe[safe_query_value(k)] = safe_query_value(v)

                    full = endpoint + "?" + _ulbase.urlencode(safe)
                    resp = _ul.urlopen(full.encode("utf-8") if isinstance(full, unicode) else full, timeout=timeout_sec)
                    raw = resp.read()

                    payload = None
                    try:
                        payload = _json.loads(raw.decode("utf-8"))
                    except Exception:
                        try:
                            payload = _json.loads(raw)
                        except Exception:
                            payload = None

                    candidate = _extract_class_detail_candidate(payload)
                    if not isinstance(candidate, dict):
                        continue

                    count = len(list(api_value(candidate, "classProperties", []) or []))
                    if count == 0:
                        saw_explicit_empty = True
                    if best_payload is None or count > best_count:
                        best_payload = candidate
                        best_count = count
                    if count > 0:
                        return best_payload, best_count, saw_explicit_empty
                except Exception:
                    pass

        return best_payload, best_count, saw_explicit_empty

    def _get_class_detail_cached(class_uri, dict_uri, allow_network=True, timeout_sec=8):
        cache_key = u"{}|{}".format(
            normalize_text(dict_uri or ""),
            normalize_text(class_uri or "")
        )

        details_cache = session_cache.setdefault("class_details_by_key", {})
        no_props_cache = session_cache.setdefault("no_properties_keys", set())

        if cache_key in no_props_cache:
            return "no-properties", None, cache_key

        cached_detail = details_cache.get(cache_key)
        if isinstance(cached_detail, dict):
            return "cached", cached_detail, cache_key

        if not allow_network:
            return "none", None, cache_key

        payload, count, saw_explicit_empty = _query_class_detail_payload(class_uri, dict_uri, timeout_sec=timeout_sec)
        if isinstance(payload, dict) and count > 0:
            details_cache[cache_key] = dict(payload)
            return "fetched", payload, cache_key

        if saw_explicit_empty:
            no_props_cache.add(cache_key)
            return "no-properties", None, cache_key

        return "none", None, cache_key

    class ClassificationDialog(forms.WPFWindow):
        def __init__(self, preselected_dict_uri=None):
            xaml_path = os.path.join(os.path.dirname(__file__), "dialog.xaml")
            forms.WPFWindow.__init__(self, xaml_path)
            self._url         = url.rstrip("/")
            self._all_classes = []
            self._dicts       = []
            self._loaded_dict_uri = ""
            self._pending_dict_uri = ""
            self._dropdown_open_selected_index = -1
            self._deferred_pick_request = None
            self._preselected_dict_uri = preselected_dict_uri or ""
            self._suspend_dict_selection_handler = False
            self._selected_class_data = None
            self._selected_class_dict_data = None
            self._ifc_mapping_options = []
            self._selected_ifc_mapping = None
            self._ifc_mapping_ready = False
            self._class_profile_detail_ready = False
            self._updating_ifc_mapping_combo = False
            self._relation_selection_generation = 0
            self._ifc_candidate_generation = 0
            self._ifc_search_timer = None
            self._ifc_search_text_box = None
            self._updating_ifc_search_combo = False
            self._ifc_filter_generation = 0
            self._relations_load_generation = 0
            self._relation_request_active = False
            self._dialog_closed = False
            self._selected_ifc_entities = []
            self._active_ifc_filter_codes = []
            self._class_list_items_by_uri = {}
            self._all_class_data_by_uri = {}
            self._updating_class_list = False
            self._updating_profile = False
            self._relation_fetch_lock = threading.Lock()
            self.UrlDisplay.Text = self._url
            self._load_dictionaries()

        def _api_get(self, endpoint, params=None):
            """IronPython GET request to the external classification REST API."""
            import urllib2 as _ul, urllib as _ulbase, json as _json
            full = self._url + endpoint
            if params:
                safe = []
                for k, v in params.items():
                    values = list(v) if isinstance(v, (list, tuple)) else [v]
                    for value in values:
                        safe.append((
                            safe_query_value(k),
                            safe_query_value(value)
                        ))
                full = full + "?" + _ulbase.urlencode(safe)
            resp = _ul.urlopen(full.encode("utf-8") if isinstance(full, unicode) else full, timeout=30)
            raw  = resp.read()
            return _json.loads(raw.decode("utf-8"))

        def _get(self, endpoint, params=None):
            return self._api_get(endpoint, params)

        def _class_definition_text(self, class_data):
            for field_name in ("definition", "descriptionPart", "description"):
                definition = safe_unicode(api_value(class_data, field_name) or "").strip()
                if definition:
                    return definition
            return ""

        def _class_list_label(self, class_data, show_hierarchy=False):
            from System.Windows.Controls import TextBlock
            from System.Windows.Documents import Run

            name = safe_unicode(api_value(class_data, "name") or "(unnamed class)")
            code = safe_unicode(api_value(class_data, "code") or api_value(class_data, "referenceCode") or "")
            title = TextBlock()
            depth = max(0, int(class_data.get("_depth", 0) or 0)) if show_hierarchy else 0
            if show_hierarchy and depth:
                title.Inlines.Add(Run(u"↳ "))
            name_run = Run(name)
            name_run.FontWeight = System.Windows.FontWeights.SemiBold
            title.Inlines.Add(name_run)
            if code:
                code_run = Run(" ({})".format(code))
                code_run.FontWeight = System.Windows.FontWeights.Normal
                title.Inlines.Add(code_run)
            title.TextWrapping = System.Windows.TextWrapping.Wrap
            title.Margin = System.Windows.Thickness(depth * 12, 0, 0, 0)
            return title

        def _dictionary_data_for_uri(self, dictionary_uri):
            target_uri = normalize_text(dictionary_uri)
            for dictionary in self._dicts:
                if normalize_text(api_value(dictionary, "uri") or "") == target_uri:
                    return dictionary
            return {
                "name": dictionary_uri or "(dictionary)",
                "uri": dictionary_uri or "",
            }

        def _new_class_list_item(self, class_data, dictionary_data):
            from System.Windows.Controls import ListBoxItem

            item = ListBoxItem()
            item.Content = self._class_list_label(class_data)
            item.Tag = {
                "kind": "class",
                "data": class_data,
                "dict_data": dictionary_data,
            }
            tooltip = safe_unicode(
                api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
            )
            definition = self._class_definition_text(class_data)
            if definition:
                tooltip = "{}\n\n{}".format(tooltip, definition) if tooltip else definition
            item.ToolTip = tooltip
            return item

        def _get_class_relations_data(self, class_uri):
            import time

            relations_cache = session_cache.setdefault("class_relations_by_uri", {})
            inflight = session_cache.setdefault("relations_inflight_uris", set())
            while True:
                self._relation_fetch_lock.acquire()
                try:
                    cached = relations_cache.get(class_uri)
                    if cached is not None:
                        return cached
                    if class_uri not in inflight:
                        inflight.add(class_uri)
                        owner = True
                    else:
                        owner = False
                finally:
                    self._relation_fetch_lock.release()

                if not owner:
                    for _ in range(300):
                        time.sleep(0.1)
                        self._relation_fetch_lock.acquire()
                        try:
                            cached = relations_cache.get(class_uri)
                            still_inflight = class_uri in inflight
                        finally:
                            self._relation_fetch_lock.release()
                        if cached is not None:
                            return cached
                        if not still_inflight:
                            raise ValueError("The concurrent relations request did not return data.")
                    raise ValueError("Timed out waiting for the relations request.")
                try:
                    relation_data = self._fetch_class_relations_page(class_uri, 0)
                    self._relation_fetch_lock.acquire()
                    try:
                        relations_cache[class_uri] = relation_data
                    finally:
                        self._relation_fetch_lock.release()
                    return relation_data
                finally:
                    self._relation_fetch_lock.acquire()
                    try:
                        inflight.discard(class_uri)
                    finally:
                        self._relation_fetch_lock.release()

        def _fetch_class_relations_page(self, class_uri, offset):
            page_size = 20
            payload = self._get("/api/Class/Relations/v1", {
                "ClassUri": class_uri,
                "GetReverseRelations": "false",
                "Offset": str(offset),
                "Limit": str(page_size),
            })
            if not isinstance(payload, dict):
                raise ValueError("The relations endpoint returned an invalid response.")
            raw_relations = api_value(payload, "classRelations", [])
            if not isinstance(raw_relations, list):
                raise ValueError("The relations endpoint returned an invalid classRelations list.")

            relations = []
            for relation in raw_relations:
                if not isinstance(relation, dict):
                    continue
                normalized_relation = dict(relation)
                normalized_relation["classUri"] = safe_unicode(
                    api_value(relation, "classUri") or ""
                ).strip()
                normalized_relation["className"] = safe_unicode(
                    api_value(relation, "className") or ""
                ).strip()
                normalized_relation["dictionaryUri"] = safe_unicode(
                    api_value(relation, "dictionaryUri") or ""
                ).strip()
                relations.append(normalized_relation)

            total_count = int(api_value(payload, "totalCount", len(relations)) or 0)
            if total_count < offset + len(relations):
                total_count = offset + len(relations)
            if not relations and offset < total_count:
                raise ValueError("The relations endpoint returned an empty page before the last offset.")

            next_offset = offset + len(relations)
            if next_offset >= total_count:
                next_offset = None

            return {
                "relations": relations,
                "related_ifc_entity_names": self._ifc_names_from_relations(relations),
                "total_count": total_count,
                "offset": offset,
                "next_offset": next_offset,
            }

        def _clear_relations(self, message):
            self._updating_profile = True
            self._updating_ifc_mapping_combo = True
            try:
                self.ProfileClassName.Text = "Select a class"
                self.ProfileDefinitionText.Text = ""
                self.ProfileIfcMappingText.Text = "Not loaded"
                self.IfcMappingComboBox.Items.Clear()
                self.IfcMappingComboBox.IsEnabled = False
                self.ClassHierarchyListBox.Items.Clear()
                self.RelationsListBox.Items.Clear()
                self.LoadMoreRelationsBtn.Visibility = System.Windows.Visibility.Collapsed
                self.LoadMoreRelationsBtn.IsEnabled = False
                self.RelationsStatusText.Text = message
            finally:
                self._updating_profile = False
                self._updating_ifc_mapping_combo = False
            self._ifc_mapping_options = []
            self._selected_ifc_mapping = None
            self._ifc_mapping_ready = False
            self._class_profile_detail_ready = False

        def _render_class_profile(self, class_data, dictionary_data):
            from System.Windows.Documents import Run

            class_uri = safe_unicode(
                api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
            ).strip()
            class_name = safe_unicode(api_value(class_data, "name") or "(unnamed class)")
            class_code = safe_unicode(
                api_value(class_data, "code") or api_value(class_data, "referenceCode") or ""
            )
            self._updating_profile = True
            try:
                self.ProfileClassName.Inlines.Clear()
                name_run = Run(class_name)
                name_run.FontWeight = System.Windows.FontWeights.SemiBold
                self.ProfileClassName.Inlines.Add(name_run)
                if class_code:
                    code_run = Run(" ({})".format(class_code))
                    code_run.FontWeight = System.Windows.FontWeights.Normal
                    self.ProfileClassName.Inlines.Add(code_run)
                self.ProfileDefinitionText.Text = self._class_definition_text(class_data)
                self._updating_ifc_mapping_combo = True
                try:
                    self.IfcMappingComboBox.Items.Clear()
                    self.IfcMappingComboBox.IsEnabled = False
                finally:
                    self._updating_ifc_mapping_combo = False
                self.ProfileIfcMappingText.Text = "Loading IFC mapping classes..."

                self._render_class_hierarchy(class_data, dictionary_data)

                self.RelationsListBox.Items.Clear()
                self.LoadMoreRelationsBtn.Visibility = System.Windows.Visibility.Collapsed
                self.LoadMoreRelationsBtn.IsEnabled = False
                self.RelationsStatusText.Text = "Loading relations..."
            finally:
                self._updating_profile = False

        def _render_class_hierarchy(self, class_data, dictionary_data):
            from System.Windows.Controls import ListBoxItem

            class_uri = safe_unicode(
                api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
            ).strip()
            hierarchy = []
            seen_uris = set()
            raw_ancestors = api_value(class_data, "hierarchy", [])
            if not isinstance(raw_ancestors, list) or not raw_ancestors:
                raw_ancestors = class_data.get("_ancestorClasses") or []
            for ancestor in raw_ancestors:
                if not isinstance(ancestor, dict):
                    continue
                ancestor_uri = safe_unicode(
                    api_value(ancestor, "uri") or api_value(ancestor, "classUri") or ""
                ).strip()
                ancestor_key = normalize_text(ancestor_uri)
                if not ancestor_uri or ancestor_key == normalize_text(class_uri):
                    continue
                ancestor_data = self._all_class_data_by_uri.get(
                    ancestor_key,
                    ancestor
                )
                hierarchy.append((ancestor_data, ancestor_uri))
                seen_uris.add(ancestor_key)

            hierarchy.append((class_data, class_uri))
            self.ClassHierarchyListBox.Items.Clear()
            for depth, (item_data, item_uri) in enumerate(hierarchy):
                hierarchy_data = dict(item_data)
                hierarchy_data["_depth"] = depth
                hierarchy_item = ListBoxItem()
                hierarchy_item.Content = self._class_list_label(
                    hierarchy_data,
                    show_hierarchy=True
                )
                hierarchy_item.Tag = {
                    "data": item_data,
                    "dict_data": self._dictionary_data_for_uri(
                        api_value(item_data, "dictionaryUri")
                        or api_value(item_data, "dictionary_uri")
                        or (dictionary_data or {}).get("uri")
                        or ""
                    ),
                }
                hierarchy_item.ToolTip = item_uri
                self.ClassHierarchyListBox.Items.Add(hierarchy_item)

        def ClassHierarchyListBox_SelectionChanged(self, sender, args):
            if self._updating_profile:
                return
            selected_item = self.ClassHierarchyListBox.SelectedItem
            if not selected_item:
                return
            tag = selected_item.Tag if isinstance(selected_item.Tag, dict) else {}
            class_data = tag.get("data")
            if isinstance(class_data, dict):
                self._navigate_to_class_data(class_data, tag.get("dict_data") or {})

        def LoadMoreRelations_Click(self, sender, args):
            class_data = self._selected_class_data or {}
            class_uri = safe_unicode(
                api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
            ).strip()
            relation_data = session_cache.setdefault("class_relations_by_uri", {}).get(class_uri)
            if not class_uri or not isinstance(relation_data, dict):
                self.RelationsStatusText.Text = "Load relations for a class first."
                return
            next_offset = relation_data.get("next_offset")
            if next_offset is None:
                self.LoadMoreRelationsBtn.Visibility = System.Windows.Visibility.Collapsed
                return
            self._load_class_relations_page(class_uri, int(next_offset))

        def _ensure_selected_class_relations(self):
            class_data = self._selected_class_data or {}
            class_uri = safe_unicode(
                api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
            ).strip()
            if not class_uri:
                return

            relation_data = session_cache.setdefault("class_relations_by_uri", {}).get(class_uri)
            if relation_data is not None:
                self._render_class_relations(class_uri, relation_data)
                return
            if self._relation_request_active:
                self.RelationsStatusText.Text = "Loading selected class relations..."
                return
            self.RelationsStatusText.Text = "Loading relations..."
            self._load_class_relations_page(class_uri, 0)

        def _load_class_relations_page(self, class_uri, offset):
            if self._relation_request_active:
                return

            self._relation_request_active = True
            selection_generation = self._relation_selection_generation
            load_generation = self._relations_load_generation
            self.LoadMoreRelationsBtn.IsEnabled = False
            self.RelationsStatusText.Text = "Loading relations..."

            def _worker():
                page = None
                error = None
                try:
                    if offset == 0:
                        page = self._get_class_relations_data(class_uri)
                    else:
                        page = self._fetch_class_relations_page(class_uri, offset)
                except Exception as ex:
                    error = safe_unicode(ex)

                def _update_view():
                    self._relation_request_active = False
                    if load_generation != self._relations_load_generation:
                        if not self._dialog_closed:
                            self._ensure_selected_class_relations()
                        return

                    if error:
                        if selection_generation == self._relation_selection_generation:
                            self.RelationsStatusText.Text = "Could not load relations: {}".format(error)
                            selected_class = self._selected_class_data or {}
                            selected_uri = safe_unicode(
                                api_value(selected_class, "uri")
                                or api_value(selected_class, "classUri")
                                or ""
                            ).strip()
                            if normalize_text(selected_uri) == normalize_text(class_uri):
                                selected_class["ifc_mapping_error"] = error
                                selected_class["ifc_mapping_loaded"] = False
                                self._ifc_mapping_ready = bool(
                                    self._selected_ifc_mapping
                                    or (
                                        not self._ifc_mapping_options
                                        and self._class_profile_detail_ready
                                    )
                                )
                                self.IfcMappingComboBox.IsEnabled = bool(self._ifc_mapping_options)
                                self._update_classification_action_state()
                                if self._selected_ifc_mapping:
                                    self.ProfileIfcMappingText.Text = (
                                        "Selected for IFC export: {}. Additional mappings could not "
                                        "be loaded: {}".format(
                                            self._ifc_mapping_label(self._selected_ifc_mapping),
                                            error
                                        )
                                    )
                                else:
                                    self.ProfileIfcMappingText.Text = (
                                        "Could not load IFC mapping: {}. Classification can proceed "
                                        "without an IFC mapping.".format(error)
                                    )
                                cached = session_cache.setdefault(
                                    "class_relations_by_uri", {}
                                ).get(class_uri)
                                if cached and cached.get("next_offset") is not None:
                                    self.LoadMoreRelationsBtn.IsEnabled = True
                        else:
                            self._ensure_selected_class_relations()
                        return

                    relation_cache = session_cache.setdefault("class_relations_by_uri", {})
                    relation_data_for_view = page
                    if offset > 0:
                        try:
                            self._relation_fetch_lock.acquire()
                            try:
                                cached = relation_cache.get(class_uri)
                                if cached is None or cached.get("next_offset") != offset:
                                    raise ValueError("The requested relations page is out of date.")
                                cached["relations"].extend(page.get("relations") or [])
                                cached["related_ifc_entity_names"] = sorted(
                                    set(
                                        list(cached.get("related_ifc_entity_names") or [])
                                        + list(page.get("related_ifc_entity_names") or [])
                                    ),
                                    key=lambda value: safe_unicode(value).lower()
                                )
                                cached["total_count"] = page.get("total_count")
                                cached["next_offset"] = page.get("next_offset")
                                relation_data_for_view = cached
                            finally:
                                self._relation_fetch_lock.release()
                        except Exception as ex:
                            if selection_generation == self._relation_selection_generation:
                                self.RelationsStatusText.Text = (
                                    "Could not display more relations: {}".format(ex)
                                )
                            return

                    selected_class = self._selected_class_data or {}
                    selected_uri = safe_unicode(
                        api_value(selected_class, "uri")
                        or api_value(selected_class, "classUri")
                        or ""
                    ).strip()
                    if (
                        selection_generation != self._relation_selection_generation
                        or normalize_text(selected_uri) != normalize_text(class_uri)
                    ):
                        self._ensure_selected_class_relations()
                        return

                    try:
                        self._render_class_relations(class_uri, relation_data_for_view)
                    except Exception as ex:
                        self.RelationsStatusText.Text = (
                            "Could not display relations: {}".format(ex)
                        )
                        self.ProfileIfcMappingText.Text = (
                            "Could not display IFC mapping: {}".format(ex)
                        )

                if not self._dialog_closed:
                    self.Dispatcher.BeginInvoke(System.Action(_update_view))

            thread = threading.Thread(target=_worker)
            thread.daemon = True
            thread.start()

        def _render_class_relations(self, class_uri, relation_data):
            from System.Windows.Controls import ComboBoxItem, ListBoxItem, TextBlock

            valid_relations = [
                relation for relation in relation_data.get("relations", [])
                if isinstance(relation, dict)
            ]
            related_ifc_names = list(
                relation_data.get("related_ifc_entity_names")
                or self._ifc_names_from_relations(valid_relations)
            )
            selected_class = self._selected_class_data or {}
            selected_uri = safe_unicode(
                api_value(selected_class, "uri") or api_value(selected_class, "classUri") or ""
            ).strip()
            if normalize_text(selected_uri) == normalize_text(class_uri):
                detail_ifc_names = api_value(selected_class, "relatedIfcEntityNames", []) or []
                if not isinstance(detail_ifc_names, list):
                    detail_ifc_names = []
                relation_ifc_names = self._ifc_names_from_relations(valid_relations)
                detail_ifc_names = [
                    safe_unicode(name).strip()
                    for name in detail_ifc_names
                    if safe_unicode(name).strip()
                ]
                related_ifc_names = sorted(
                    set(related_ifc_names + relation_ifc_names + detail_ifc_names),
                    key=lambda value: value.lower()
                )
                selected_class["related_ifc_entity_names"] = related_ifc_names
                mapping_complete = relation_data.get("next_offset") is None
                selected_class["ifc_mapping_loaded"] = mapping_complete
                selected_class.pop("ifc_mapping_error", None)
                previous_mapping_uri = normalize_text(
                    (self._selected_ifc_mapping or {}).get("class_uri")
                )
                previous_mapping_code = normalize_text(
                    (self._selected_ifc_mapping or {}).get("code")
                )
                mapping_options = self._ifc_mappings_from_relations(valid_relations)
                known_mapping_codes = set(
                    normalize_text(mapping.get("code")) for mapping in mapping_options
                )
                for ifc_name in detail_ifc_names if isinstance(detail_ifc_names, list) else []:
                    ifc_code = safe_unicode(ifc_name).strip()
                    if not ifc_code or normalize_text(ifc_code) in known_mapping_codes:
                        continue
                    mapping_options.append({
                        "dict_name": "IFC",
                        "dict_uri": "",
                        "code": ifc_code,
                        "name": ifc_code,
                        "class_uri": "",
                    })
                    known_mapping_codes.add(normalize_text(ifc_code))
                mapping_options.sort(
                    key=lambda mapping: (
                        mapping.get("name", "").lower(),
                        mapping.get("code", "").lower()
                    )
                )
                self._ifc_mapping_options = mapping_options
                self._ifc_mapping_ready = bool(mapping_options) or (
                    mapping_complete and self._class_profile_detail_ready
                )
                self._updating_ifc_mapping_combo = True
                try:
                    self.IfcMappingComboBox.Items.Clear()
                    selected_index = -1
                    for index, mapping in enumerate(mapping_options):
                        option = ComboBoxItem()
                        option.Content = self._ifc_mapping_label(mapping)
                        option.Tag = mapping
                        self.IfcMappingComboBox.Items.Add(option)
                        if (
                            previous_mapping_uri
                            and normalize_text(mapping.get("class_uri")) == previous_mapping_uri
                        ) or (
                            not previous_mapping_uri
                            and previous_mapping_code
                            and normalize_text(mapping.get("code")) == previous_mapping_code
                        ):
                            selected_index = index
                    if selected_index < 0 and len(mapping_options) == 1:
                        selected_index = 0
                    self.IfcMappingComboBox.SelectedIndex = selected_index
                    self._selected_ifc_mapping = (
                        mapping_options[selected_index] if selected_index >= 0 else None
                    )
                    self.IfcMappingComboBox.IsEnabled = bool(mapping_options)
                finally:
                    self._updating_ifc_mapping_combo = False

                if self._selected_ifc_mapping:
                    self.ProfileIfcMappingText.Text = "Selected for IFC export: {}".format(
                        self._ifc_mapping_label(self._selected_ifc_mapping)
                    )
                elif len(mapping_options) > 1:
                    self.ProfileIfcMappingText.Text = (
                        "Select an IFC mapping to use for IFC export."
                    )
                elif mapping_complete:
                    self.ProfileIfcMappingText.Text = "No IFC mapping found."
                else:
                    self.ProfileIfcMappingText.Text = (
                        "No mapping found in the loaded relations; load more to check."
                    )
                self._update_classification_action_state()

            relations_by_type = {}
            for relation in valid_relations:
                relation_type = safe_unicode(api_value(relation, "relationType") or "Other")
                if relation_type.lower() in ("hasreference", "hasreferences"):
                    continue
                relations_by_type.setdefault(relation_type, []).append(relation)

            self.RelationsListBox.Items.Clear()
            displayed_count = 0
            for relation_type in sorted(relations_by_type.keys(), key=lambda value: value.lower()):
                group_header = ListBoxItem()
                group_text = TextBlock()
                group_text.Text = "{} ({})".format(
                    relation_type,
                    len(relations_by_type[relation_type])
                )
                group_text.FontWeight = System.Windows.FontWeights.SemiBold
                group_header.Content = group_text
                group_header.IsEnabled = False
                self.RelationsListBox.Items.Add(group_header)

                for relation in relations_by_type[relation_type]:
                    relation_uri = safe_unicode(api_value(relation, "classUri") or "").strip()
                    class_data = self._all_class_data_by_uri.get(
                        normalize_text(relation_uri)
                    )
                    if isinstance(class_data, dict):
                        class_data = dict(class_data)
                    else:
                        class_data = dict(relation)
                        class_data["uri"] = relation_uri
                        class_data["name"] = (
                            api_value(relation, "className") or "(unnamed class)"
                        )

                    item = ListBoxItem()
                    item.Content = self._class_list_label(class_data)
                    item.Tag = {
                        "kind": "related_class",
                        "relation": relation,
                        "data": class_data if normalize_text(relation_uri) in self._all_class_data_by_uri else None,
                    }
                    item.ToolTip = relation_uri
                    self.RelationsListBox.Items.Add(item)
                    displayed_count += 1

            has_more = relation_data.get("next_offset") is not None
            self.LoadMoreRelationsBtn.Visibility = (
                System.Windows.Visibility.Visible
                if has_more
                else System.Windows.Visibility.Collapsed
            )
            self.LoadMoreRelationsBtn.IsEnabled = has_more and not self._relation_request_active
            if displayed_count:
                self.RelationsStatusText.Text = (
                    "Showing {} related class(es).".format(displayed_count)
                )
            else:
                self.RelationsStatusText.Text = "No related classes."

        def _ifc_names_from_relations(self, relations):
            names = []
            seen = set()
            for relation in relations:
                if not isinstance(relation, dict):
                    continue
                relation_type = safe_unicode(api_value(relation, "relationType") or "")
                if relation_type.lower() not in ("hasreference", "hasreferences"):
                    continue
                class_uri = safe_unicode(api_value(relation, "classUri") or "").rstrip("/")
                ifc_name = class_uri.rsplit("/", 1)[-1]
                if not ifc_name.lower().startswith("ifc"):
                    ifc_name = safe_unicode(api_value(relation, "className") or "")
                if ifc_name and ifc_name not in seen:
                    seen.add(ifc_name)
                    names.append(ifc_name)
            return sorted(names, key=lambda value: value.lower())

        def _ifc_mappings_from_relations(self, relations):
            mappings = []
            seen = set()
            for relation in relations:
                if not isinstance(relation, dict):
                    continue
                relation_type = safe_unicode(api_value(relation, "relationType") or "")
                if relation_type.lower() not in ("hasreference", "hasreferences"):
                    continue
                class_uri = safe_unicode(api_value(relation, "classUri") or "").strip()
                dictionary_uri = safe_unicode(
                    api_value(relation, "dictionaryUri") or ""
                ).strip()
                code = class_uri.rstrip("/").rsplit("/", 1)[-1]
                class_name = safe_unicode(api_value(relation, "className") or "").strip()
                dictionary_data = self._dictionary_data_for_uri(dictionary_uri)
                key = (normalize_text(class_uri), normalize_text(dictionary_uri))
                if not class_uri or key in seen:
                    continue
                seen.add(key)
                mappings.append({
                    "dict_name": safe_unicode(
                        api_value(dictionary_data, "name") or dictionary_uri
                    ).strip(),
                    "dict_uri": dictionary_uri,
                    "code": code,
                    "name": class_name or code,
                    "class_uri": class_uri,
                })
            return sorted(
                mappings,
                key=lambda mapping: (
                    mapping.get("name", "").lower(),
                    mapping.get("code", "").lower()
                )
            )

        def _ifc_mapping_label(self, mapping):
            name = safe_unicode(mapping.get("name") or mapping.get("code") or "")
            code = safe_unicode(mapping.get("code") or "")
            if code and normalize_text(code) not in normalize_text(name):
                return "{} ({})".format(name, code)
            return name

        def _update_classification_action_state(self):
            has_class = bool(self._selected_class_data)
            mapping_selected = bool(self._selected_ifc_mapping)
            can_assign = (
                has_class
                and self._ifc_mapping_ready
                and (not self._ifc_mapping_options or mapping_selected)
            )
            self.AssignToSelectionBtn.IsEnabled = can_assign
            self.SelectAndAssignBtn.IsEnabled = can_assign

        def IfcMappingComboBox_SelectionChanged(self, sender, args):
            if self._updating_ifc_mapping_combo:
                return
            selected_item = self.IfcMappingComboBox.SelectedItem
            tag = selected_item.Tag if selected_item else None
            self._selected_ifc_mapping = tag if isinstance(tag, dict) else None
            if self._selected_ifc_mapping:
                self.ProfileIfcMappingText.Text = "Selected for IFC export: {}".format(
                    self._ifc_mapping_label(self._selected_ifc_mapping)
                )
            elif self._ifc_mapping_options:
                self.ProfileIfcMappingText.Text = (
                    "Select an IFC mapping to use for IFC export."
                )
            self._update_classification_action_state()

        def _set_selected_class(self, class_data, dictionary_data):
            self._relation_selection_generation += 1
            self._selected_class_data = dict(class_data or {})
            self._selected_class_dict_data = dict(dictionary_data or {})
            self._ifc_mapping_options = []
            self._selected_ifc_mapping = None
            self._ifc_mapping_ready = False
            self._class_profile_detail_ready = False
            self._update_classification_action_state()
            class_name = (
                api_value(self._selected_class_data, "name")
                or api_value(self._selected_class_data, "code")
                or ""
            )
            self._set_status("Selected class: {}".format(class_name))

        def _activate_class_list_item(self, item):
            tag = item.Tag if isinstance(item.Tag, dict) else {}
            class_data = tag.get("data")
            if not isinstance(class_data, dict):
                return
            dictionary_data = tag.get("dict_data") or {}
            self._set_selected_class(class_data, dictionary_data)
            self._render_class_profile(self._selected_class_data, self._selected_class_dict_data)
            self._ensure_selected_class_profile_details()
            self._ensure_selected_class_relations()

        def _ensure_selected_class_profile_details(self):
            class_data = self._selected_class_data or {}
            class_uri = safe_unicode(
                api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
            ).strip()
            if not class_uri:
                return

            detail_cache = session_cache.setdefault("class_profile_details_by_uri", {})
            cached = detail_cache.get(normalize_text(class_uri))
            if isinstance(cached, dict):
                class_data.update(cached)
                self._class_profile_detail_ready = True
                self.ProfileDefinitionText.Text = self._class_definition_text(class_data)
                self._render_class_hierarchy(
                    class_data, self._selected_class_dict_data or {}
                )
                relations = session_cache.setdefault(
                    "class_relations_by_uri", {}
                ).get(class_uri)
                if isinstance(relations, dict):
                    self._render_class_relations(class_uri, relations)
                else:
                    self._update_classification_action_state()
                return

            dictionary_uri = safe_unicode(
                api_value(self._selected_class_dict_data or {}, "uri") or ""
            ).strip()
            selection_generation = self._relation_selection_generation

            def _worker():
                detail = None
                detail_error = None
                try:
                    detail, _, _ = _query_class_detail_payload(
                        class_uri, dictionary_uri, timeout_sec=8
                    )
                    if not isinstance(detail, dict):
                        detail = None
                        detail_error = "The class endpoint returned no class details."
                except Exception as ex:
                    detail = None
                    detail_error = safe_unicode(ex)

                def _update_view():
                    if (
                        self._dialog_closed
                        or selection_generation != self._relation_selection_generation
                    ):
                        return
                    selected = self._selected_class_data or {}
                    selected_uri = safe_unicode(
                        api_value(selected, "uri") or api_value(selected, "classUri") or ""
                    ).strip()
                    if normalize_text(selected_uri) != normalize_text(class_uri):
                        return
                    self._class_profile_detail_ready = True
                    if detail is None:
                        self.RelationsStatusText.Text = (
                            "Class details unavailable; showing the loaded dictionary hierarchy. "
                            "{}".format(detail_error or "")
                        )
                        self._update_classification_action_state()
                        relations = session_cache.setdefault(
                            "class_relations_by_uri", {}
                        ).get(class_uri)
                        if isinstance(relations, dict):
                            self._render_class_relations(class_uri, relations)
                        return

                    detail_cache[normalize_text(class_uri)] = dict(detail)
                    selected.update(detail)
                    self.ProfileDefinitionText.Text = self._class_definition_text(selected)
                    self._render_class_hierarchy(
                        selected, self._selected_class_dict_data or {}
                    )
                    relations = session_cache.setdefault(
                        "class_relations_by_uri", {}
                    ).get(class_uri)
                    if isinstance(relations, dict):
                        self._render_class_relations(class_uri, relations)

                if not self._dialog_closed:
                    self.Dispatcher.BeginInvoke(System.Action(_update_view))

            thread = threading.Thread(target=_worker)
            thread.daemon = True
            thread.start()

        def _navigate_to_class_data(self, class_data, dictionary_data):
            class_uri = safe_unicode(
                api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
            ).strip()
            if not class_uri:
                self._set_status("The class has no URI and cannot be selected.")
                return

            target_dictionary_uri = safe_unicode(
                api_value(dictionary_data, "uri") or self._loaded_dict_uri
            ).strip()
            if target_dictionary_uri and target_dictionary_uri != self._loaded_dict_uri:
                target_index = -1
                for index, dictionary in enumerate(self._dicts):
                    if normalize_text(api_value(dictionary, "uri") or "") == normalize_text(
                        target_dictionary_uri
                    ):
                        target_index = index
                        break
                if target_index >= 0:
                    self.DictionaryComboBox.SelectedIndex = target_index
                    self._pending_dict_uri = target_dictionary_uri
                    self._load_classes(target_dictionary_uri)
                    self.SearchBox.Text = ""

            item = self._class_list_items_by_uri.get(normalize_text(class_uri))
            if not item:
                query = safe_unicode(
                    api_value(class_data, "code")
                    or api_value(class_data, "referenceCode")
                    or api_value(class_data, "name")
                    or ""
                ).strip()
                if query and self.SearchBox.Text != query:
                    self.SearchBox.Text = query
                item = self._class_list_items_by_uri.get(normalize_text(class_uri))
                if not item and self.SearchBox.Text:
                    self.SearchBox.Text = ""
                    item = self._class_list_items_by_uri.get(normalize_text(class_uri))

            if item:
                if item.IsSelected:
                    self._activate_class_list_item(item)
                else:
                    item.IsSelected = True
                self.ClassListBox.ScrollIntoView(item)
                return

            self._set_selected_class(class_data, dictionary_data)
            self._render_class_profile(self._selected_class_data, self._selected_class_dict_data)
            self._ensure_selected_class_profile_details()
            self.RelationsStatusText.Text = (
                "This class is not in the currently loaded dictionary list."
            )
            self._ensure_selected_class_relations()

        def _select_related_list_item(self, list_item, relation):
            class_uri = safe_unicode(api_value(relation, "classUri") or "").strip()
            if not class_uri:
                self._set_status("The related class has no class URI and cannot be selected.")
                return

            dictionary_data = self._dictionary_data_for_uri(
                safe_unicode(api_value(relation, "dictionaryUri") or "").strip()
            )
            class_data = self._all_class_data_by_uri.get(normalize_text(class_uri))
            if isinstance(class_data, dict):
                self._navigate_to_class_data(class_data, dictionary_data)
                return

            item_tag = list_item.Tag if isinstance(list_item.Tag, dict) else {}
            cached_data = item_tag.get("data")
            if isinstance(cached_data, dict):
                self._navigate_to_class_data(cached_data, dictionary_data)
                return

            self._relation_selection_generation += 1
            selection_generation = self._relation_selection_generation
            self.AssignToSelectionBtn.IsEnabled = False
            self.SelectAndAssignBtn.IsEnabled = False
            self._set_status("Loading related class details...")
            dictionary_uri = safe_unicode(api_value(relation, "dictionaryUri") or "").strip()

            def _worker():
                class_data = None
                error = None
                try:
                    payload, _, _ = _query_class_detail_payload(
                        class_uri,
                        dictionary_uri,
                        timeout_sec=8
                    )
                    if not isinstance(payload, dict):
                        raise ValueError("The class details endpoint returned no class data.")
                    class_data = dict(relation)
                    class_data.update(payload)
                    class_data["uri"] = class_uri
                    class_data["classUri"] = class_uri
                    class_code = api_value(class_data, "code") or api_value(class_data, "referenceCode")
                    if not class_code:
                        raise ValueError("The related class has no classification code.")
                    class_data["code"] = class_code
                    class_data["referenceCode"] = api_value(class_data, "referenceCode") or class_code
                    if not api_value(class_data, "name"):
                        class_data["name"] = api_value(relation, "className") or class_uri
                except Exception as ex:
                    error = safe_unicode(ex)

                def _update_view():
                    if selection_generation != self._relation_selection_generation:
                        return
                    if error:
                        self._set_status("Could not select related class: {}".format(error))
                        return
                    self._navigate_to_class_data(
                        class_data,
                        self._dictionary_data_for_uri(dictionary_uri)
                    )

                if not self._dialog_closed:
                    self.Dispatcher.BeginInvoke(System.Action(_update_view))

            thread = threading.Thread(target=_worker)
            thread.daemon = True
            thread.start()

        def _set_status(self, msg):
            self.StatusText.Text = msg

        def Window_Closed(self, sender, args):
            self._dialog_closed = True
            self._ifc_candidate_generation += 1
            self._ifc_filter_generation += 1
            self._relations_load_generation += 1
            if self._ifc_search_timer:
                self._ifc_search_timer.cancel()
                self._ifc_search_timer = None

        def _load_dictionaries(self):
            self._set_status("Loading dictionaries...")
            try:
                dicts = session_cache.get("dicts")
                if dicts is None:
                    result = self._get("/api/Dictionary/v1")
                    raw_dicts = api_value(result, "dictionaries", []) if isinstance(result, dict) else []
                    dicts = []
                    for dictionary in raw_dicts:
                        if not isinstance(dictionary, dict):
                            continue
                        normalized = dict(dictionary)
                        normalized["name"] = api_value(dictionary, "name") or ""
                        normalized["uri"] = api_value(dictionary, "uri") or ""
                        normalized["version"] = api_value(dictionary, "version") or ""
                        normalized["releaseDate"] = api_value(dictionary, "releaseDate") or ""
                        dicts.append(normalized)
                    dicts = sorted(
                        dicts,
                        key=lambda dictionary: safe_unicode(dictionary.get("name") or u"").lower()
                    )
                    session_cache["dicts"] = dicts
                if not dicts:
                    self._set_status("No dictionaries found.")
                    return
                self._dicts = dicts
                self._suspend_dict_selection_handler = True
                self.DictionaryComboBox.Items.Clear()
                for d in self._dicts:
                    _dname = safe_unicode(d.get("name") or d)
                    _dver = safe_unicode(d.get("version") or d.get("releaseDate") or "").strip()
                    _dlabel = u"{} ({})".format(_dname, _dver) if _dver else _dname
                    self.DictionaryComboBox.Items.Add(_dlabel)
                self._set_status("Loaded {} dictionaries.".format(len(dicts)))
                if self._preselected_dict_uri:
                    for i, d in enumerate(self._dicts):
                        if (d.get("uri", "") or "") == self._preselected_dict_uri:
                            self.DictionaryComboBox.SelectedIndex = i
                            self._suspend_dict_selection_handler = False
                            self._pending_dict_uri = d.get("uri", "") or ""
                            self.SearchBox.Text = ""
                            self._load_classes(self._pending_dict_uri)
                            break
                    else:
                        self._suspend_dict_selection_handler = False
                else:
                    self._suspend_dict_selection_handler = False
            except Exception as ex:
                self._set_status("Error: {}".format(ex))

        def _load_classes(self, dict_uri):
            self._set_status("Loading classes...")
            self._relation_selection_generation += 1
            self._reset_ifc_search_combo("")
            self._ifc_filter_generation += 1
            self._relations_load_generation += 1
            self._active_ifc_filter_codes = []
            self._selected_ifc_entities = []
            self.ClassListBox.Items.Clear()
            self._all_classes = []
            self._all_class_data_by_uri = {}
            self._selected_class_data = None
            self._selected_class_dict_data = None
            self._clear_relations("Select a class to load its profile.")
            self._loaded_dict_uri = dict_uri or ""
            self.SearchBox.IsEnabled            = False
            self.AssignToSelectionBtn.IsEnabled = False
            self.SelectAndAssignBtn.IsEnabled   = False
            try:
                classes_by_uri = session_cache.setdefault("classes_by_uri", {})
                classes = classes_by_uri.get(dict_uri)
                if classes is None:
                    result = self._get("/api/Dictionary/v1/Classes", {"Uri": dict_uri, "UseNestedClasses": "true"})
                    root_classes = api_value(result, "classes", []) if isinstance(result, dict) else []
                    classes = self._flatten_classes(root_classes)
                    if not any((c.get("_depth", 0) or 0) > 0 for c in classes):
                        classes.sort(key=lambda c: safe_unicode(c.get("name") or u"").lower())
                    classes_by_uri[dict_uri] = classes
                self._all_classes = classes
                self._all_class_data_by_uri = {}
                for class_data in classes:
                    class_uri = safe_unicode(
                        api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
                    ).strip()
                    if class_uri:
                        self._all_class_data_by_uri[normalize_text(class_uri)] = class_data
                self._populate_list(classes)
                self.SearchBox.IsEnabled = True
                self._set_status("Loaded {} classes.".format(len(classes)))
            except Exception as ex:
                self._set_status("Error: {}".format(ex))

        def _flatten_classes(self, classes, depth=0, parent=None, ancestors=None):
            flat = []
            ancestors = list(ancestors or [])
            for cls in list(classes or []):
                if not isinstance(cls, dict):
                    continue

                entry = dict(cls)
                entry["uri"] = api_value(cls, "uri") or api_value(cls, "classUri") or ""
                entry["code"] = api_value(cls, "code") or ""
                entry["referenceCode"] = api_value(cls, "referenceCode") or entry["code"]
                entry["name"] = api_value(cls, "name") or ""
                entry["descriptionPart"] = api_value(cls, "descriptionPart") or ""
                entry["related_ifc_entity_names"] = list(
                    api_value(cls, "relatedIfcEntityNames")
                    or api_value(cls, "related_ifc_entity_names")
                    or []
                )
                entry["ifc_mapping_loaded"] = any(
                    safe_unicode(key).lower() in ("relatedifcentitynames", "related_ifc_entity_names")
                    for key in cls.keys()
                )
                entry["_depth"] = int(depth)
                entry["_parentClassUri"] = safe_unicode(api_value(parent, "uri") or "") if parent else ""
                entry["_parentClassCode"] = safe_unicode(api_value(parent, "code") or "") if parent else ""
                entry["_parentClassName"] = safe_unicode(api_value(parent, "name") or "") if parent else ""
                entry["_ancestorClasses"] = list(ancestors)
                flat.append(entry)

                node = {
                    "uri": safe_unicode(api_value(cls, "uri") or api_value(cls, "classUri") or ""),
                    "code": safe_unicode(api_value(cls, "code") or api_value(cls, "referenceCode") or ""),
                    "name": safe_unicode(api_value(cls, "name") or ""),
                }
                next_ancestors = list(ancestors)
                if node.get("uri"):
                    next_ancestors.append(node)

                children = api_value(cls, "children", []) or []
                if isinstance(children, list) and children:
                    flat.extend(self._flatten_classes(children, depth + 1, cls, next_ancestors))

            return flat

        def _populate_list(self, classes, preserve_selection=False):
            selected_uri = ""
            if preserve_selection and self._selected_class_data:
                selected_uri = safe_unicode(
                    api_value(self._selected_class_data, "uri")
                    or api_value(self._selected_class_data, "classUri")
                    or ""
                ).strip()
            self._relation_selection_generation += 1
            self._updating_class_list = True
            self.ClassListBox.Items.Clear()
            self._selected_class_data = None
            self._selected_class_dict_data = None
            self.AssignToSelectionBtn.IsEnabled = False
            self.SelectAndAssignBtn.IsEnabled = False
            self._clear_relations("Select a class to load its profile.")
            self._class_list_items_by_uri = {}
            idx = self.DictionaryComboBox.SelectedIndex
            dictionary_data = self._dicts[idx] if (idx >= 0 and idx < len(self._dicts)) else {}
            try:
                sorted_classes = sorted(
                    list(classes or []),
                    key=lambda class_data: (
                        safe_unicode(api_value(class_data, "name") or "").lower(),
                        safe_unicode(
                            api_value(class_data, "code")
                            or api_value(class_data, "referenceCode")
                            or ""
                        ).lower()
                    )
                )
                for class_data in sorted_classes:
                    item = self._new_class_list_item(class_data, dictionary_data)
                    class_uri = safe_unicode(
                        api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
                    ).strip()
                    if class_uri:
                        self._class_list_items_by_uri[normalize_text(class_uri)] = item
                    self.ClassListBox.Items.Add(item)
            finally:
                self._updating_class_list = False
            if selected_uri:
                selected_item = self._class_list_items_by_uri.get(normalize_text(selected_uri))
                if selected_item:
                    selected_item.IsSelected = True
                    self.ClassListBox.ScrollIntoView(selected_item)

        def _get_selected_class(self):
            return self._selected_class_data

        def _get_selected_dictionary(self):
            if self._selected_class_dict_data:
                return self._selected_class_dict_data
            idx = self.DictionaryComboBox.SelectedIndex
            return self._dicts[idx] if (idx >= 0 and idx < len(self._dicts)) else {}

        def _apply_to_elements(self, element_ids, show_done_alert=True, open_properties_after=False):
            cls_data = self._get_selected_class()
            if not cls_data:
                forms.alert("Please select a class first.", title="Notice")
                return 0, 0, None
            if not self._ifc_mapping_ready or (
                self._ifc_mapping_options and not self._selected_ifc_mapping
            ):
                forms.alert(
                    "Wait for the IFC mapping relations to load and select a mapping if multiple are available.",
                    title="IFC mapping"
                )
                return 0, 0, None
            dict_data = self._get_selected_dictionary()

            success, errors, tx_ex = apply_classification_to_elements(
                element_ids, cls_data, dict_data, self._selected_ifc_mapping
            )
            if tx_ex is not None:
                forms.alert(
                    "Classification write failed due to an unexpected Revit transaction error.",
                    title="Error"
                )
                return 0, 0, tx_ex
            msg = "Classified {} element(s).".format(success)
            if errors:
                msg += " {} error(s).".format(errors)
            self._set_status(msg)
            if show_done_alert:
                forms.alert(msg, title="Done")

            if open_properties_after and success > 0:
                run_post_classification_property_flow(
                    list(element_ids or []),
                    cls_data,
                    dict_data,
                    success
                )

            return success, errors, None

        def _remove_selected_classifications(self, selected_rows):
            legacy_schema = Schema.Lookup(System.Guid(_CLS_SCHEMA_GUID_STR))
            multi_schema = Schema.Lookup(System.Guid(_CLS_MULTI_SCHEMA_GUID_STR))
            mapping_schema = Schema.Lookup(System.Guid(_IFC_MAPPING_SCHEMA_GUID_STR))
            legacy_fields = None
            if legacy_schema:
                legacy_fields = {
                    "Code": legacy_schema.GetField("Code"),
                    "Name": legacy_schema.GetField("Name"),
                    "ClassUri": legacy_schema.GetField("ClassUri"),
                    "DictionaryName": legacy_schema.GetField("DictionaryName"),
                    "DictionaryUri": legacy_schema.GetField("DictionaryUri"),
                }
            multi_items_field = multi_schema.GetField("ItemsJson") if multi_schema else None
            mapping_items_field = mapping_schema.GetField("ItemsJson") if mapping_schema else None

            selected_by_elem = {}
            for row in selected_rows:
                try:
                    eid = row.element_id
                    if not eid:
                        continue
                    code = (row.classification_code or "").strip()
                    dname = (row.classification_dict_name or "").strip()
                    duri = (row.classification_dict_uri or "").strip()
                    cname = (row.classification_name or "").strip()
                    curi = (row.classification_uri or "").strip()
                    if not code and not dname:
                        continue
                    key = eid.IntegerValue
                    selected_by_elem.setdefault(key, []).append((
                        normalize_text(dname),
                        normalize_text(duri),
                        normalize_text(code),
                        normalize_text(cname),
                        normalize_text(curi),
                    ))
                except Exception:
                    pass

            if not selected_by_elem:
                forms.alert("Please select one or more classification rows in the overview.", title="Notice")
                return

            def _clear_all_named_params(elem, param_name):
                try:
                    for param in elem.Parameters:
                        try:
                            if param.Definition and param.Definition.Name == param_name and not param.IsReadOnly:
                                param.Set("")
                        except Exception:
                            pass
                except Exception:
                    pass

            def _matches_selector(item, selector):
                s_dname, s_duri, s_code, s_cname, s_curi = selector
                i_dname = normalize_text(item.get("dict_name", ""))
                i_duri = normalize_text(item.get("dict_uri", ""))
                i_code = normalize_text(item.get("code", ""))
                i_cname = normalize_text(item.get("name", ""))
                i_curi = normalize_text(item.get("class_uri", ""))

                if s_duri and i_duri and s_duri != i_duri:
                    return False
                if s_dname and s_dname != i_dname:
                    return False
                if s_code and s_code != i_code:
                    return False
                if s_cname and i_cname and s_cname != i_cname:
                    return False
                if s_curi and i_curi and s_curi != i_curi:
                    return False
                return True

            elements_changed, removed_lines, errors = 0, 0, 0
            with Transaction(doc, "Remove External Classification") as t:
                t.Start()
                for eid_int, selectors in selected_by_elem.items():
                    try:
                        elem = doc.GetElement(ElementId(eid_int))
                        if not elem or not elem.IsValidObject:
                            continue

                        existing = load_element_classifications(
                            elem,
                            legacy_schema=legacy_schema,
                            legacy_fields=legacy_fields,
                            multi_schema=multi_schema,
                            multi_items_field=multi_items_field
                        )
                        if not existing:
                            continue

                        keep_items = []
                        local_removed = 0
                        removed_class_uris = []
                        for it in existing:
                            matched = False
                            for sel in selectors:
                                if _matches_selector(it, sel):
                                    matched = True
                                    break
                            if matched:
                                local_removed += 1
                                try:
                                    rem_uri = (it.get("class_uri", "") or "").strip()
                                    if rem_uri:
                                        removed_class_uris.append(rem_uri)
                                except Exception:
                                    pass
                            else:
                                keep_items.append(it)

                        if local_removed == 0:
                            continue

                        if mapping_schema and mapping_items_field and removed_class_uris:
                            existing_mappings = load_element_ifc_mappings(
                                elem, mapping_schema, mapping_items_field
                            )
                            removed_uri_keys = set(
                                normalize_text(uri) for uri in removed_class_uris
                            )
                            kept_mappings = [
                                item for item in existing_mappings
                                if normalize_text(item.get("source_class_uri"))
                                not in removed_uri_keys
                            ]
                            if len(kept_mappings) != len(existing_mappings):
                                store_element_ifc_mappings(
                                    elem, kept_mappings, mapping_schema, mapping_items_field
                                )

                        if keep_items:
                            store_element_classifications(
                                elem,
                                keep_items,
                                legacy_schema=legacy_schema,
                                legacy_fields=legacy_fields,
                                multi_schema=multi_schema,
                                multi_items_field=multi_items_field
                            )
                        else:
                            if legacy_schema:
                                try:
                                    entity = elem.GetEntity(legacy_schema)
                                    if entity and entity.IsValid():
                                        elem.DeleteEntity(legacy_schema)
                                except Exception:
                                    pass

                            if multi_schema:
                                try:
                                    entity_multi = elem.GetEntity(multi_schema)
                                    if entity_multi and entity_multi.IsValid():
                                        elem.DeleteEntity(multi_schema)
                                except Exception:
                                    pass

                            for pname in (
                                "ClassificationCodePset",
                                "ClassificationName",
                                "ClassificationSystem",
                                "ClassificationCode",
                                "ClassificationCode(2)",
                                "ClassificationCode(3)",
                                "ClassificationCode(4)",
                                "ClassificationCode(5)",
                            ):
                                _clear_all_named_params(elem, pname)

                        # Keep properties storage consistent with removed classifications.
                        for rem_uri in set(removed_class_uris):
                            try:
                                pe.delete_class_properties(elem, rem_uri)
                            except Exception:
                                pass

                        elements_changed += 1
                        removed_lines += local_removed
                    except Exception:
                        errors += 1
                t.Commit()

            msg = "Removed {} classification line(s) on {} element(s).".format(removed_lines, elements_changed)
            if errors:
                msg += " {} error(s).".format(errors)
            self._set_status(msg)
            forms.alert(msg, title="Done")

        def DictionaryComboBox_SelectionChanged(self, sender, args):
            if self._suspend_dict_selection_handler:
                return
            idx = self.DictionaryComboBox.SelectedIndex
            if idx >= 0 and idx < len(self._dicts):
                self._pending_dict_uri = self._dicts[idx].get("uri", "") or ""

        def DictionaryComboBox_DropDownOpened(self, sender, args):
            self._dropdown_open_selected_index = self.DictionaryComboBox.SelectedIndex

        def DictionaryComboBox_DropDownClosed(self, sender, args):
            idx = self.DictionaryComboBox.SelectedIndex
            selection_changed = (idx != self._dropdown_open_selected_index)
            if selection_changed and self._pending_dict_uri and self._pending_dict_uri != self._loaded_dict_uri:
                self.SearchBox.Text = ""
                self._load_classes(self._pending_dict_uri)

        def SearchBox_TextChanged(self, sender, args):
            query = safe_unicode(self.SearchBox.Text or "").strip().lower()
            had_ifc_filter = bool(self._active_ifc_filter_codes)
            self._ifc_filter_generation += 1
            self._active_ifc_filter_codes = []
            if had_ifc_filter and query:
                self._selected_ifc_entities = []
                self._reset_ifc_search_combo("")
            self._populate_list(self._filter_classes(query))
            if had_ifc_filter:
                self.IfcFilterStatusText.Text = (
                    "IFC filter cleared; showing text-search results."
                )
                self._set_status("IFC filter cleared; showing text-search results.")

        def _filter_classes(self, query):
            query = safe_unicode(query or "").strip().lower()
            if not query:
                return list(self._all_classes)

            filtered = []
            for class_data in self._all_classes:
                fields = (
                    api_value(class_data, "name") or "",
                    api_value(class_data, "code") or "",
                    api_value(class_data, "referenceCode") or "",
                )
                if any(query in safe_unicode(value).lower() for value in fields):
                    filtered.append(class_data)
            return filtered

        def _ifc_dictionary_uri(self):
            cached_uri = session_cache.get("ifc_dictionary_uri")
            if cached_uri:
                return cached_uri

            candidates = []
            dictionaries = list(self._dicts)
            for dictionary in dictionaries:
                dictionary_uri = safe_unicode(api_value(dictionary, "uri") or "").strip()
                if "/uri/buildingsmart/ifc/" not in dictionary_uri.lower():
                    continue
                if api_value(dictionary, "isLatestVersion") is True:
                    session_cache["ifc_dictionary_uri"] = dictionary_uri
                    return dictionary_uri
                candidates.append(dictionary_uri)

            if not candidates:
                payload = self._get("/api/Dictionary/v1", {
                    "Uri": "https://identifier.buildingsmart.org/uri/buildingsmart/ifc/",
                })
                dictionaries = api_value(payload, "dictionaries", []) if isinstance(payload, dict) else []
                for dictionary in dictionaries:
                    dictionary_uri = safe_unicode(api_value(dictionary, "uri") or "").strip()
                    if not dictionary_uri:
                        continue
                    if api_value(dictionary, "isLatestVersion") is True:
                        session_cache["ifc_dictionary_uri"] = dictionary_uri
                        return dictionary_uri
                    candidates.append(dictionary_uri)

            if candidates:
                dictionary_uri = sorted(candidates)[-1]
                session_cache["ifc_dictionary_uri"] = dictionary_uri
                return dictionary_uri

            raise ValueError("The latest buildingSMART IFC dictionary was not found.")

        def IfcClassSearchComboBox_Loaded(self, sender, args):
            if self._ifc_search_text_box:
                return
            sender.ApplyTemplate()
            self._ifc_search_text_box = sender.Template.FindName(
                "PART_EditableTextBox",
                sender
            )
            if self._ifc_search_text_box is None:
                self.IfcFilterStatusText.Text = "Could not initialize the IFC class search field."
                return
            self._ifc_search_text_box.TextChanged += self.IfcClassSearchComboBox_TextChanged

        def _reset_ifc_search_combo(self, text):
            self._ifc_candidate_generation += 1
            if self._ifc_search_timer:
                self._ifc_search_timer.cancel()
                self._ifc_search_timer = None

            self._updating_ifc_search_combo = True
            try:
                self.IfcClassSearchComboBox.IsDropDownOpen = False
                self.IfcClassSearchComboBox.Items.Clear()
                self.IfcClassSearchComboBox.SelectedIndex = -1
                self.IfcClassSearchComboBox.Text = text or ""
            finally:
                self._updating_ifc_search_combo = False

        def IfcClassSearchComboBox_TextChanged(self, sender, args):
            if self._updating_ifc_search_combo:
                return
            query = safe_unicode(sender.Text or "").strip()
            selected = self.IfcClassSearchComboBox.SelectedItem
            if selected and safe_unicode(selected.Content or "").strip() == query:
                return
            self._reset_ifc_search_combo(query)
            generation = self._ifc_candidate_generation

            if len(query) < 2:
                self.IfcFilterStatusText.Text = "Enter at least 2 characters to search IFC classes."
                return

            self.IfcFilterStatusText.Text = "Searching IFC classes..."
            self._ifc_search_timer = threading.Timer(
                0.35,
                self._search_ifc_classes,
                args=(query, generation)
            )
            self._ifc_search_timer.daemon = True
            self._ifc_search_timer.start()

        def _search_ifc_classes(self, query, generation):
            if self._dialog_closed or generation != self._ifc_candidate_generation:
                return

            classes = []
            total_count = 0
            error = None
            try:
                ifc_dictionary_uri = self._ifc_dictionary_uri()
                payload = self._get("/api/Class/Search/v1", {
                    "SearchText": query,
                    "DictionaryUris": [ifc_dictionary_uri],
                    "Limit": "50",
                })
                classes = api_value(payload, "classes", []) if isinstance(payload, dict) else []
                total_count = api_value(payload, "totalCount", len(classes)) or 0
            except Exception as ex:
                error = safe_unicode(ex)

            def _update_candidates():
                if self._dialog_closed or generation != self._ifc_candidate_generation:
                    return
                self._ifc_search_timer = None
                from System.Windows.Controls import ComboBoxItem

                if error:
                    self.IfcFilterStatusText.Text = "Could not search IFC classes: {}".format(error)
                    return

                self._updating_ifc_search_combo = True
                try:
                    combo = self.IfcClassSearchComboBox
                    combo.IsDropDownOpen = False
                    combo.Items.Clear()
                    combo.SelectedIndex = -1
                    for class_data in classes:
                        if not isinstance(class_data, dict):
                            continue
                        code = safe_unicode(
                            api_value(class_data, "referenceCode")
                            or api_value(class_data, "code")
                            or ""
                        ).strip()
                        if not code:
                            continue
                        name = safe_unicode(api_value(class_data, "name") or code).strip()
                        candidate = ComboBoxItem()
                        candidate.Content = "{} ({})".format(name, code)
                        candidate.Tag = {"code": code, "name": name}
                        combo.Items.Add(candidate)
                    combo.Text = query
                    if combo.Items.Count and combo.IsKeyboardFocusWithin:
                        combo.IsDropDownOpen = True
                finally:
                    self._updating_ifc_search_combo = False

                if total_count > len(classes):
                    self.IfcFilterStatusText.Text = (
                        "Showing {} of {} matches; refine the search.".format(
                            len(classes), total_count
                        )
                    )
                else:
                    self.IfcFilterStatusText.Text = "{} IFC class(es) found.".format(
                        self.IfcClassSearchComboBox.Items.Count
                    )

            if not self._dialog_closed:
                self.Dispatcher.BeginInvoke(System.Action(_update_candidates))

        def IfcClassSearchComboBox_SelectionChanged(self, sender, args):
            if self._updating_ifc_search_combo:
                return
            candidate = self.IfcClassSearchComboBox.SelectedItem
            if not candidate:
                return
            data = candidate.Tag if isinstance(candidate.Tag, dict) else {}
            code = safe_unicode(data.get("code") or "").strip()
            if not code:
                return
            self._selected_ifc_entities = [{
                "code": code,
                "name": safe_unicode(data.get("name") or code),
            }]
            self._updating_ifc_search_combo = True
            try:
                self.IfcClassSearchComboBox.Text = safe_unicode(candidate.Content)
                self.IfcClassSearchComboBox.IsDropDownOpen = False
            finally:
                self._updating_ifc_search_combo = False
            self.ApplyIfcFilter_Click(sender, args)

        def _query_classes_for_ifc_filter(self, dictionary_uri, entity_codes):
            results = []
            offset = 0
            page_size = 200
            total_count = None
            while total_count is None or offset < total_count:
                payload = self._get("/api/Dictionary/v1/Classes", {
                    "Uri": dictionary_uri,
                    "UseNestedClasses": "false",
                    "RelatedIfcEntities": entity_codes,
                    "Offset": str(offset),
                    "Limit": str(page_size),
                })
                if not isinstance(payload, dict):
                    raise ValueError("The IFC filter endpoint returned an invalid response.")
                page = api_value(payload, "classes", [])
                if not isinstance(page, list):
                    raise ValueError("The IFC filter endpoint returned an invalid class list.")
                results.extend(page)
                count_value = api_value(payload, "classesTotalCount")
                if count_value is None:
                    count_value = api_value(payload, "classesCount")
                total_count = int(count_value or 0)
                if not page:
                    break
                offset += len(page)
                if offset >= total_count:
                    break
            return results

        def ApplyIfcFilter_Click(self, sender, args):
            entity_codes = [
                safe_unicode(entity.get("code") or "").strip()
                for entity in self._selected_ifc_entities[:1]
                if safe_unicode(entity.get("code") or "").strip()
            ]
            if not entity_codes:
                self.IfcFilterStatusText.Text = "Select an IFC class from the search results."
                return
            selected_entity = self._selected_ifc_entities[0]
            dictionary_uri = self._loaded_dict_uri
            if not dictionary_uri:
                self.IfcFilterStatusText.Text = "Select a dictionary first."
                return

            self._ifc_filter_generation += 1
            generation = self._ifc_filter_generation
            self.IfcFilterStatusText.Text = "Filtering by {}...".format(
                selected_entity.get("name") or entity_codes[0]
            )
            self._set_status("Applying IFC class filter...")

            def _worker():
                classes = None
                error = None
                try:
                    classes = self._query_classes_for_ifc_filter(dictionary_uri, entity_codes)
                except Exception as ex:
                    error = safe_unicode(ex)

                def _show_results():
                    if generation != self._ifc_filter_generation:
                        return
                    if error:
                        self.IfcFilterStatusText.Text = "IFC filter failed: {}".format(error)
                        self._set_status("Could not apply IFC filter: {}".format(error))
                        return

                    classes_by_uri = {}
                    for class_data in self._all_classes:
                        uri = safe_unicode(
                            api_value(class_data, "uri") or api_value(class_data, "classUri") or ""
                        ).strip()
                        if uri:
                            classes_by_uri[normalize_text(uri)] = class_data

                    filtered_classes = []
                    seen_uris = set()
                    for result in classes or []:
                        if not isinstance(result, dict):
                            continue
                        class_uri = safe_unicode(
                            api_value(result, "uri") or api_value(result, "classUri") or ""
                        ).strip()
                        uri_key = normalize_text(class_uri)
                        if not uri_key or uri_key in seen_uris:
                            continue
                        seen_uris.add(uri_key)
                        class_data = classes_by_uri.get(uri_key)
                        if class_data is None:
                            class_data = self._flatten_classes([result])[0]
                        filtered_classes.append(class_data)

                    self.SearchBox.Text = ""
                    self._active_ifc_filter_codes = list(entity_codes)
                    self._populate_list(filtered_classes)
                    self.IfcFilterStatusText.Text = "{} classes match {} ({}).".format(
                        len(filtered_classes),
                        selected_entity.get("name") or entity_codes[0],
                        entity_codes[0]
                    )
                    self._set_status(
                        "{} classes match IFC filter: {}".format(
                            len(filtered_classes),
                            entity_codes[0]
                        )
                    )

                self.Dispatcher.BeginInvoke(System.Action(_show_results))

            thread = threading.Thread(target=_worker)
            thread.daemon = True
            thread.start()

        def ClearIfcFilter_Click(self, sender, args):
            self._ifc_filter_generation += 1
            self._active_ifc_filter_codes = []
            self._selected_ifc_entities = []
            self._reset_ifc_search_combo("")
            self.SearchBox.Text = ""
            self._populate_list(self._all_classes)
            self._set_status("IFC filter cleared; showing all dictionary classes.")

        def ClassListBox_SelectionChanged(self, sender, args):
            if self._updating_class_list:
                return
            selected_item = self.ClassListBox.SelectedItem
            if not selected_item:
                self._relation_selection_generation += 1
                self._selected_class_data = None
                self._selected_class_dict_data = None
                self.AssignToSelectionBtn.IsEnabled = False
                self.SelectAndAssignBtn.IsEnabled = False
                self._clear_relations("Select a class to load its profile.")
                return
            self._activate_class_list_item(selected_item)

        def RelationsListBox_SelectionChanged(self, sender, args):
            selected_item = self.RelationsListBox.SelectedItem
            if not selected_item:
                return
            tag = selected_item.Tag if isinstance(selected_item.Tag, dict) else {}
            if tag.get("kind") != "related_class":
                return
            self._select_related_list_item(selected_item, tag.get("relation") or {})

        def _should_open_properties(self):
            try:
                return bool(self.AutoOpenPropertiesCheckBox.IsChecked)
            except Exception:
                return True

        def AssignToSelection_Click(self, sender, args):
            sel_ids = list(uidoc.Selection.GetElementIds())
            if not sel_ids:
                forms.alert("No elements selected.\nPlease select elements in Revit first.", title="Notice")
                return
            self._apply_to_elements(sel_ids, open_properties_after=self._should_open_properties())

        def SelectAndAssign_Click(self, sender, args):
            cls_data = self._get_selected_class()
            if not cls_data:
                forms.alert("Please select a class first.", title="Notice")
                return
            dict_data = self._get_selected_dictionary()
            self._deferred_pick_request = {
                "class_data": dict(cls_data),
                "dict_data": {
                    "name": dict_data.get("name", ""),
                    "uri": dict_data.get("uri", "")
                },
                "ifc_mapping": dict(self._selected_ifc_mapping)
                if self._selected_ifc_mapping else None,
                "open_properties_after": self._should_open_properties(),
            }
            self.Close()

        def Close_Click(self, sender, args):
            self.Close()

        def Tab_SelectionChanged(self, sender, args):
            if args.OriginalSource != self.MainTabControl:
                return
            if self.MainTabControl.SelectedIndex == 1:
                self._load_overview()
            elif self.MainTabControl.SelectedIndex == 2:
                self._load_properties()

        def RefreshOverview_Click(self, sender, args):
            self._load_overview()

        def RefreshProperties_Click(self, sender, args):
            self._load_properties()

        def _load_properties(self):
            import clr
            clr.AddReference('PresentationFramework')
            clr.AddReference('PresentationCore')
            clr.AddReference('WindowsBase')
            from System.Windows import Thickness, FontWeights
            from System.Windows.Controls import TreeViewItem, Grid, ColumnDefinition, TextBlock
            from System.Windows import GridLength, GridUnitType
            from System.Windows.Media import FontFamily
            import Autodesk.Revit.DB as DB_inner

            self.PropertiesTree.Items.Clear()
            properties_count = 0

            def _build_property_row(name_text, value_text, type_text, is_header=False):
                row_grid = Grid()
                row_grid.MinWidth = 560
                col_name = ColumnDefinition()
                col_name.Width = GridLength(240, GridUnitType.Pixel)
                row_grid.ColumnDefinitions.Add(col_name)

                col_value = ColumnDefinition()
                col_value.Width = GridLength(1, GridUnitType.Star)
                row_grid.ColumnDefinitions.Add(col_value)

                col_type = ColumnDefinition()
                col_type.Width = GridLength(140, GridUnitType.Pixel)
                row_grid.ColumnDefinitions.Add(col_type)

                cell_name = TextBlock(Text=name_text)
                cell_name.Margin = Thickness(0, 0, 8, 0)
                cell_name.FontWeight = FontWeights.SemiBold if is_header else FontWeights.Normal
                cell_name.FontFamily = FontFamily("Consolas")
                Grid.SetColumn(cell_name, 0)

                cell_value = TextBlock(Text=value_text)
                cell_value.Margin = Thickness(0, 0, 8, 0)
                cell_value.FontWeight = FontWeights.SemiBold if is_header else FontWeights.Normal
                cell_value.FontFamily = FontFamily("Consolas")
                Grid.SetColumn(cell_value, 1)

                cell_type = TextBlock(Text=type_text)
                cell_type.FontWeight = FontWeights.SemiBold if is_header else FontWeights.Normal
                cell_type.FontFamily = FontFamily("Consolas")
                Grid.SetColumn(cell_type, 2)

                row_grid.Children.Add(cell_name)
                row_grid.Children.Add(cell_value)
                row_grid.Children.Add(cell_type)
                return row_grid

            def _decode_display_text(raw_value):
                txt = decode_escaped_text(raw_value)
                return txt if txt else u"(empty)"

            legacy_schema = Schema.Lookup(System.Guid(_CLS_SCHEMA_GUID_STR))
            legacy_fields = None
            if legacy_schema:
                legacy_fields = {
                    "Code": legacy_schema.GetField("Code"),
                    "Name": legacy_schema.GetField("Name"),
                    "ClassUri": legacy_schema.GetField("ClassUri"),
                    "DictionaryName": legacy_schema.GetField("DictionaryName"),
                    "DictionaryUri": legacy_schema.GetField("DictionaryUri"),
                }
            multi_schema = Schema.Lookup(System.Guid(_CLS_MULTI_SCHEMA_GUID_STR))
            multi_items_field = multi_schema.GetField("ItemsJson") if multi_schema else None

            try:
                all_ids = list(DB_inner.FilteredElementCollector(doc).WhereElementIsNotElementType().ToElementIds())

                for eid in all_ids:
                    try:
                        elem = doc.GetElement(eid)
                        if not elem or not elem.IsValidObject:
                            continue

                        elem_props = pe.load_all_class_properties(elem)
                        if not elem_props:
                            continue

                        class_name_by_uri = {}
                        try:
                            cls_entries = load_element_classifications(
                                elem,
                                legacy_schema=legacy_schema,
                                legacy_fields=legacy_fields,
                                multi_schema=multi_schema,
                                multi_items_field=multi_items_field
                            )
                            for cls_entry in cls_entries:
                                cls_uri = (cls_entry.get("class_uri") or "").strip()
                                cls_name = (cls_entry.get("name") or cls_entry.get("code") or "").strip()
                                if cls_uri and cls_name:
                                    class_name_by_uri[cls_uri] = cls_name
                        except Exception:
                            pass

                        try:
                            elem_name = elem.Name or "Unknown"
                        except Exception:
                            elem_name = "Unknown"

                        elem_item = TreeViewItem()
                        elem_item.Header = u"{}  [ID: {}]".format(elem_name, eid.IntegerValue)
                        elem_item.Tag = (eid.IntegerValue, "element")
                        elem_item.IsExpanded = True

                        for class_uri, property_data in elem_props.items():
                            class_item = TreeViewItem()
                            class_name = class_name_by_uri.get(class_uri, "")
                            if class_name:
                                class_item.Header = u"Class: {}".format(class_name)
                            else:
                                class_item.Header = u"Class: {}".format(class_uri[:50] + "..." if len(class_uri) > 50 else class_uri)
                            class_item.ToolTip = class_uri
                            class_item.Tag = (eid.IntegerValue, class_uri, "class")
                            class_item.IsExpanded = True

                            psets = property_data.get("property_sets", [])
                            for pset in psets:
                                pset_item = TreeViewItem()
                                enabled_count = len([p for p in pset.get("properties", []) if p.get("enabled")])
                                pset_item.Header = u"{}  ({} enabled)".format(pset.get("name", "PropertySet"), enabled_count)
                                pset_item.Tag = (eid.IntegerValue, class_uri, pset.get("name", ""), "pset")
                                pset_item.IsExpanded = True

                                pset_header_item = TreeViewItem()
                                pset_header_item.Header = _build_property_row("Name", "Value", "Type", is_header=True)
                                pset_header_item.IsEnabled = False
                                pset_header_item.Focusable = False
                                pset_item.Items.Add(pset_header_item)

                                for prop in pset.get("properties", []):
                                    has_value = prop.get("value") not in (None, "")
                                    if prop.get("enabled") or has_value:
                                        prop_item = TreeViewItem()
                                        prop_name = prop.get("name", "")
                                        prop_val = prop.get("value", "")
                                        prop_type = prop.get("dataType", "")
                                        if not prop_type or str(prop_type).strip().lower() in ("none", "null", ""):
                                            prop_type = "undefined"

                                        prop_val_display = _decode_display_text(prop_val)

                                        prop_item.Header = _build_property_row(
                                            unicode(prop_name or ""),
                                            unicode(prop_val_display or ""),
                                            unicode(prop_type or "undefined")
                                        )
                                        prop_item.Tag = (eid.IntegerValue, class_uri, pset.get("name", ""), prop_name, prop_val)
                                        pset_item.Items.Add(prop_item)
                                        properties_count += 1

                                class_item.Items.Add(pset_item)

                            elem_item.Items.Add(class_item)

                        self.PropertiesTree.Items.Add(elem_item)
                    except Exception:
                        pass

                if properties_count > 0:
                    self.PropertiesStatusText.Text = u"Showing: {} configured properties on {} element(s)".format(
                        properties_count, self.PropertiesTree.Items.Count
                    )
                else:
                    self.PropertiesStatusText.Text = "No properties configured yet. Configure in classification dialog."
            except Exception as ex:
                self.PropertiesStatusText.Text = "Error loading properties: {}".format(str(ex)[:80])

        def PropertiesTree_MouseDoubleClick(self, sender, args):
            import Autodesk.Revit.DB as DB_local
            from Autodesk.Revit.DB import Transaction as TX_local

            def _decode_for_edit(raw_value):
                return decode_escaped_text(raw_value)

            selected = sender.SelectedItem
            if not selected or not hasattr(selected, 'Tag') or not selected.Tag:
                return

            tag = selected.Tag
            if not isinstance(tag, tuple) or len(tag) != 5:
                return

            try:
                eid_int, class_uri, pset_name, prop_name, current_val = tag
                eid = DB_local.ElementId(eid_int)
                elem = doc.GetElement(eid)
                if not elem or not elem.IsValidObject:
                    return

                current_display = _decode_for_edit(current_val)

                from pyrevit import forms as prf
                new_value = prf.ask_for_string(
                    current_display or "",
                    title="Edit Property Value",
                    prompt=u"New value for '{}':\n(Current: {})".format(prop_name, current_display or "(empty)")
                )

                if new_value is not None:
                    tx = TX_local(doc, "Update Property Value")
                    tx.Start()
                    ok = False
                    try:
                        ok = bool(pe.update_property_value(elem, class_uri, pset_name, prop_name, new_value))
                        if ok:
                            tx.Commit()
                        else:
                            tx.RollBack()
                    except Exception:
                        try:
                            tx.RollBack()
                        except Exception:
                            pass
                        raise

                    if ok:
                        self._load_properties()
                        self.PropertiesStatusText.Text = u"Updated: {}".format(prop_name)
                    else:
                        self.PropertiesStatusText.Text = u"Update failed: {}".format(prop_name)
            except Exception:
                self.PropertiesStatusText.Text = u"Error: Operation failed"

        def _get_selected_overview_element_ids(self):
            element_ids = []
            seen = set()
            try:
                for item in self.OverviewList.SelectedItems:
                    try:
                        if item and hasattr(item, "element_id") and item.element_id:
                            key = item.element_id.IntegerValue
                            if key in seen:
                                continue
                            seen.add(key)
                            element_ids.append(item.element_id)
                    except Exception:
                        pass
            except Exception:
                pass
            return element_ids

        def SelectOverviewInModel_Click(self, sender, args):
            element_ids = self._get_selected_overview_element_ids()
            if not element_ids:
                forms.alert("Please select one or more rows in the overview first.", title="Notice")
                return
            try:
                id_list = System.Collections.Generic.List[ElementId]()
                for eid in element_ids:
                    id_list.Add(eid)
                uidoc.Selection.SetElementIds(id_list)
                uidoc.ShowElements(id_list)
                self._set_status("Selected {} element(s) in the model.".format(len(element_ids)))
            except Exception as ex:
                self._set_status("Selection error: {}".format(ex))

        def RemoveOverviewSelected_Click(self, sender, args):
            selected_rows = list(self.OverviewList.SelectedItems)
            if not selected_rows:
                forms.alert("Please select one or more rows in the overview first.", title="Notice")
                return
            self._remove_selected_classifications(selected_rows)
            self._load_overview()

        def _load_overview(self):
            self.OverviewList.Items.Clear()
            self.OverviewStats.Text = u""
            self._set_status(u"Loading overview...")
            legacy_schema = Schema.Lookup(System.Guid(_CLS_SCHEMA_GUID_STR))
            legacy_fields = None
            if legacy_schema:
                legacy_fields = {
                    "Code": legacy_schema.GetField("Code"),
                    "Name": legacy_schema.GetField("Name"),
                    "ClassUri": legacy_schema.GetField("ClassUri"),
                    "DictionaryName": legacy_schema.GetField("DictionaryName"),
                    "DictionaryUri": legacy_schema.GetField("DictionaryUri"),
                }
            multi_schema = Schema.Lookup(System.Guid(_CLS_MULTI_SCHEMA_GUID_STR))
            multi_items_field = multi_schema.GetField("ItemsJson") if multi_schema else None
            try:
                element_records = []
                active_view = doc.ActiveView
                if active_view:
                    collector = FilteredElementCollector(doc, active_view.Id).WhereElementIsNotElementType()
                else:
                    collector = FilteredElementCollector(doc).WhereElementIsNotElementType()
                for elem in collector:
                    cat = elem.Category
                    if not cat or cat.CategoryType != CategoryType.Model:
                        continue
                    if not elem.IsValidObject:
                        continue
                    if is_camera_element(elem):
                        continue
                    entries = load_element_classifications(
                        elem,
                        legacy_schema=legacy_schema,
                        legacy_fields=legacy_fields,
                        multi_schema=multi_schema,
                        multi_items_field=multi_items_field
                    )
                    cat_name = (cat.Name if cat else "")
                    try:
                        elem_name = elem.Name or str(elem.Id.IntegerValue)
                    except Exception:
                        elem_name = str(elem.Id.IntegerValue)
                    element_records.append((elem, entries, cat_name, elem_name))

                element_records.sort(key=lambda rec: (
                    0 if rec[1] else 1,
                    (rec[2] or "").lower(),
                    (rec[3] or "").lower()
                ))

                items = []
                for elem, entries, _, _ in element_records:
                    if entries:
                        for idx, entry in enumerate(entries):
                            items.append(OverviewItem(elem, classification_item=entry, show_element_data=(idx == 0)))
                    else:
                        items.append(OverviewItem(elem, classification_item=None, show_element_data=True))

                for item in items:
                    self.OverviewList.Items.Add(item)

                classified = sum(1 for _, entries, _, _ in element_records if entries)
                total = len(element_records)
                total_cls_rows = sum(len(entries) for _, entries, _, _ in element_records)
                view_name = active_view.Name if active_view else "Active View"
                self.OverviewStats.Text = u"{} of {} model elements classified in {} ({} classifications)".format(
                    classified, total, view_name, total_cls_rows
                )
                self._set_status(u"Overview: {} classified, {} unclassified".format(
                    classified, total - classified))
            except Exception as ex:
                self._set_status(u"Overview error: {}".format(ex))

    def run_post_classification_property_flow(element_ids, class_data, dict_data, success_count):
        """Open property dialog after successful classification assignment."""
        try:
            if not element_ids or success_count <= 0:
                return

            class_uri = (class_data or {}).get("uri", "") or (class_data or {}).get("classUri", "")
            dict_uri = (dict_data or {}).get("uri", "")
            if not class_uri:
                return

            dialog_class_data = dict(class_data or {})
            status, payload_detail, _ = _get_class_detail_cached(
                class_uri,
                dict_uri,
                allow_network=True,
                timeout_sec=8
            )

            if status == "no-properties":
                forms.alert(
                    "The selected class has no properties.",
                    title="Properties"
                )
                return

            if isinstance(payload_detail, dict):
                merged_cached = dict(dialog_class_data or {})
                merged_cached.update(payload_detail)
                merged_cached["classProperties"] = list(payload_detail.get("classProperties", []) or [])
                dialog_class_data = merged_cached

            if "uri" not in dialog_class_data:
                dialog_class_data["uri"] = class_uri

            current_props = list((dialog_class_data or {}).get("classProperties", []) or [])
            if "classProperties" in (dialog_class_data or {}) and not current_props:
                forms.alert(
                    "The selected class has no properties.",
                    title="Properties"
                )
                return

            prop_dialog = ped.PropertyEditorDialog(doc, element_ids, dialog_class_data, dict_data or {})
            prop_dialog.ShowDialog()
        except Exception as ex:
            forms.alert("Classification saved, but the property dialog could not be opened.\n{}".format(ex), title="Properties")

    last_dict_uri = ""

    while True:
        dlg = ClassificationDialog(preselected_dict_uri=last_dict_uri)
        dlg.ShowDialog()

        req = dlg._deferred_pick_request
        if not req:
            break

        last_dict_uri = (req.get("dict_data", {}) or {}).get("uri", "") or last_dict_uri

        try:
            refs = uidoc.Selection.PickObjects(
                ObjectType.Element,
                "Select elements in the model and confirm"
            )
        except OperationCanceledException:
            continue
        except Exception:
            forms.alert("Element selection failed unexpectedly.", title="Error")
            continue

        if not refs:
            forms.alert("No elements selected.", title="Notice")
            continue

        picked_ids = [r.ElementId for r in refs if r and r.ElementId]
        if not picked_ids:
            forms.alert("No elements selected.", title="Notice")
            continue

        success, errors, tx_ex = apply_classification_to_elements(
            picked_ids,
            req.get("class_data", {}),
            req.get("dict_data", {}),
            req.get("ifc_mapping")
        )
        if tx_ex is not None:
            forms.alert(
                "Classification write failed due to an unexpected Revit transaction error.",
                title="Error"
            )
            continue

        msg = "Classified {} element(s).".format(success)
        if errors:
            msg += " {} error(s).".format(errors)
        forms.alert(msg, title="Done")

        if req.get("open_properties_after", True):
            run_post_classification_property_flow(
                picked_ids,
                req.get("class_data", {}),
                req.get("dict_data", {}),
                success
            )


main()