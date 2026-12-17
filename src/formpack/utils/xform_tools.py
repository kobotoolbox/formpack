# coding: utf-8
import re

from pyquery import PyQuery
from pyxform.builder import create_survey_element_from_dict
from pyxform.constants import SUPPORTED_SHEET_NAMES
from pyxform.xls2json import workbook_to_json
from pyxform.xls2json_backends import DefinitionData

from .flatten_content import flatten_content

DATA_TYPE_ALIASES = (
    ('add select one prompt using', 'select_one'),
    ('select one from', 'select_one'),
    ('select1', 'select_one'),
    ('select one', 'select_one'),
    ('select one from file', 'select_one_from_file'),
    ('add select multiple prompt using', 'select_multiple'),
    ('select all that apply from', 'select_multiple'),
    ('select multiple', 'select_multiple'),
    ('select all that apply', 'select_multiple'),
    ('select multiple from file', 'select_multiple_from_file'),
    ('select_one_external', 'select one external'),
    ('cascading select', 'cascading_select'),
    ('location', 'geopoint'),
    ('begin lgroup', 'begin_repeat'),
    ('end lgroup', 'end_repeat'),
    ('begin group', 'begin_group'),
    ('end group', 'end_group'),
    ('begin repeat', 'begin_repeat'),
    ('end repeat', 'end_repeat'),
    ('begin looped group', 'begin_repeat'),
    ('end looped group', 'end_repeat'),
)


def formversion_pyxform(data):
    content = flatten_content(data)
    imported_survey_json = workbook_to_json(_get_definition_data(content))
    return create_survey_element_from_dict(imported_survey_json)


def get_version_identifiers(node):
    pqi = PyQuery(node)
    return pqi.attr('id_string'), pqi.attr('version')


def parse_xml_to_xmljson(node):
    pqi = PyQuery(node)
    items = pqi[0].attrib
    out = {'tag': pqi[0].tag}
    if len(items) > 0:
        out['attributes'] = dict(items)
    if len(pqi.children()) > 0:
        out['children'] = []
        for child in pqi.children():
            out['children'].append(parse_xml_to_xmljson(child))
    else:
        out['text'] = pqi.text()
    return out


def parse_xmljson_to_data(data, parent_tags=[], output=[]):
    tag = data.get('tag')
    new_parents = parent_tags + [tag]
    if len(data.get('children', [])) > 0:
        for child in data.get('children'):
            parse_xmljson_to_data(child, new_parents, output)
    else:
        key = '/' + '/'.join(parent_tags) + '/' + tag
        val = data.get('text')
        output.append((key, val))
    return output


def parse_xml_to_data(xml_str):
    xmljson = parse_xml_to_xmljson(xml_str)
    return parse_xmljson_to_data(xmljson)


def move_untranslated_columns_first(rows):
    """
    Return `rows` with columns like `label` before columns like
    `label::French (fr)`, and without empty cells.

    pyxform >= 4 drops the translations of a row when the untranslated column
    comes last, and fails when that column is empty.
    """

    return [
        {
            column: row[column]
            for column in sorted(row, key=lambda column: ':' in column)
            if row[column] is not None
        }
        for row in rows
    ]


def normalize_data_type(data_type):
    """
    Normalize spaces and aliases for field data types
    """

    # normalize spaces
    data_type = ' '.join(data_type.split())

    # replace some common data_type aliases
    for alias, standard in DATA_TYPE_ALIASES:
        if data_type.startswith(alias):
            data_type = re.sub('^%s' % alias, standard, data_type)
            break

    return data_type


def _get_definition_data(content):
    """
    Convert flattened content to the structure `workbook_to_json()` expects
    """

    sheets = {}
    for sheet_name, rows in content.items():
        key = sheet_name.lower()
        if key not in SUPPORTED_SHEET_NAMES:
            continue
        sheets[key] = move_untranslated_columns_first(rows)
        # Without explicit headers, pyxform guesses them from the first 100
        # rows and rejects any column that appears later
        sheets[f'{key}_header'] = [
            {column: None for row in rows for column in row}
        ]
    return DefinitionData(sheet_names=list(content), **sheets)
