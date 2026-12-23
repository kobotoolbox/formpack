# coding: utf-8
import pytest

from formpack.utils.iterator import get_first_occurrence
from formpack.utils.replace_aliases import (
    replace_aliases,
    dealias_type,
    kobo_specific_sub,
    settings_header_columns,
    survey_header_columns,
)


def test_replace_select_one():
    s1 = {'survey': [{'type': 'select1 dogs'}]}
    replace_aliases(s1, in_place=True)
    assert s1['survey'][0]['type'] == 'select_one dogs'


def test_select_one_aliases_replaced():
    assert dealias_type('select1 dogs') == 'select_one dogs'
    assert dealias_type('select one dogs') == 'select_one dogs'
    assert dealias_type('select_one dogs') == 'select_one dogs'


def test_replace_select_one_from_file():
    s1 = {'survey': [{'type': 'select one from file dogs.csv'}]}
    replace_aliases(s1, in_place=True)
    assert s1['survey'][0]['type'] == 'select_one_from_file dogs.csv'


def test_true_false_value_replaced():
    # only replaced on columns with TF_COLUMNS
    s1 = {
        'survey': [
            {'type': 'text', 'required': val}
            for val in [
                True,
                'True',
                'yes',
                'true()',
                'TRUE',
                False,
                'NO',
                'no',
                'false()',
                'FALSE',
            ]
        ]
    }
    replace_aliases(s1, in_place=True)
    tfs = [row['required'] for row in s1['survey']]
    assert tfs == [True] * 5 + [False] * 5


def test_select_multiple_aliases_replaced():
    assert dealias_type('select all that apply from x') == 'select_multiple x'
    assert dealias_type('select all that apply dogs') == 'select_multiple dogs'
    assert dealias_type('select many dogs') == 'select_multiple dogs'
    assert dealias_type('select multiple dogs') == 'select_multiple dogs'
    assert dealias_type('select_many dogs') == 'select_multiple dogs'
    assert dealias_type('select_multiple dogs') == 'select_multiple dogs'


def test_replace_select_multiple_from_file():
    s1 = {'survey': [{'type': 'select multiple from file dogs.csv'}]}
    replace_aliases(s1, in_place=True)
    assert s1['survey'][0]['type'] == 'select_multiple_from_file dogs.csv'


def test_misc_types():
    assert dealias_type('begin group') == 'begin_group'
    assert dealias_type('end group') == 'end_group'
    assert dealias_type('begin repeat') == 'begin_repeat'
    assert dealias_type('end repeat') == 'end_repeat'
    assert dealias_type('begin_group') == 'begin_group'
    assert dealias_type('end_group') == 'end_group'
    assert dealias_type('begin_repeat') == 'begin_repeat'
    assert dealias_type('end_repeat') == 'end_repeat'
    assert dealias_type('imei') == 'deviceid'
    assert dealias_type('gps') == 'geopoint'


def _fail_type(_type):
    with pytest.raises(ValueError) as e:
        dealias_type(_type, strict=True)


def test_fail_unknown_types():
    _fail_type('idk')


def test_select_one_external_replaced():
    assert dealias_type('select one external x') == 'select_one_external x'


def _setting(settings_key, expected):
    _s = {}
    _s[settings_key] = 'value'
    _o = {'survey': [], 'settings': _s}
    replace_aliases(_o, in_place=True)
    assert len(_o['settings'].keys()) == 1
    assert get_first_occurrence(_o['settings']) == expected


def test_settings_get_replaced():
    _setting('title', 'form_title')
    _setting('set form title', 'form_title')
    _setting('set form id', 'id_string')
    _setting('form_id', 'id_string')
    _setting('id_string', 'id_string')
    # no change
    _setting('form_title', 'form_title')
    _setting('sms_keyword', 'sms_keyword')


def test_custom_allowed_types():
    ex1 = replace_aliases(
        {'survey': [{'type': 'x_y_z_a_b_c'}]},
        allowed_types={'xyzabc': 'x_y_z_a_b_c'},
    )
    assert ex1['survey'][0]['type'] == 'xyzabc'

    ex2 = replace_aliases(
        {'survey': [{'type': 'xyzabc'}]},
        allowed_types={
            'xyzabc': ['x_y_z_a_b_c'],
        },
    )
    assert ex2['survey'][0]['type'] == 'xyzabc'

    ex3 = replace_aliases(
        {'survey': [{'type': 'xyzabc'}]},
        allowed_types={
            'xyzabc': True,
        },
    )
    assert ex3['survey'][0]['type'] == 'xyzabc'


def test_list_name_renamed():
    ex1 = replace_aliases({'choices': [{'list name': 'mylist'}]})
    assert list(ex1['choices'][0]) == ['list_name']


# when formpack exports support choice['value'] as the identifier for the choice, then we
# will use choice['value']; until then, we will do the opposite; since both are accepted
# aliases in pyxform
# def test_choice_name_becomes_value():
#     ex1 = replace_aliases({'choices': [{'list_name': 'mylist', 'name': 'myvalue'}]})
#     c1 = ex1['choices'][0]
#     assert 'value' in c1
#     assert c1['value'] == 'myvalue'


def test_choice_value_becomes_name__temp():
    """
    In the meantime, we ensure that "value" alias is changed to "name"
    """
    ex1 = replace_aliases(
        {'choices': [{'list_name': 'mylist', 'value': 'myvalue'}]}
    )
    c1 = ex1['choices'][0]
    assert 'name' in c1
    assert c1['name'] == 'myvalue'


def _assert_column_converted_to(original, desired):
    row = {}
    row[original] = 'ABC'
    surv = {'survey': [row]}
    replace_aliases(surv, in_place=True)
    surv_keys = list(surv['survey'][0])
    assert len(surv_keys) == 1
    assert surv_keys[0] == desired


def test_survey_header_replaced():
    _assert_column_converted_to('required', 'required')
    _assert_column_converted_to('bind::required', 'required')
    _assert_column_converted_to('bind::relevant', 'relevant')


def test_kobo_specific_names_handle_n_and_m_dash():
    # n-dash
    assert kobo_specific_sub('kobo–something') == 'kobo--something'
    # m-dash
    assert kobo_specific_sub('kobo—something') == 'kobo--something'
    # normal
    assert kobo_specific_sub('kobo--something') == 'kobo--something'


def test_survey_header_aliases():
    expected = {
        'Label': 'label',
        'List_name': 'list_name',
        'Name': 'name',
        'SMS Allow Media': 'sms_allow_media',
        'SMS Date Format': 'sms_date_format',
        'SMS DateTime Format': 'sms_datetime_format',
        'SMS Field': 'sms_field',
        'SMS Option': 'sms_option',
        'SMS Response': 'sms_response',
        'SMS Separator': 'sms_separator',
        'Type': 'type',
        'audio': 'media::audio',
        'big-image': 'media::big-image',
        'bind::calculate': 'calculation',
        'bind::constraint': 'constraint',
        'bind::jr:constraintMsg': 'constraint_message',
        'bind::jr:noAppErrorString': 'no_app_error_string',
        'bind::jr:requiredMsg': 'required_message',
        'bind::readonly': 'read_only',
        'bind::relevant': 'relevant',
        'bind::required': 'required',
        'body': 'control',
        'calculate': 'calculation',
        'caption': 'label',
        'command': 'type',
        'compact_tag': 'instance::odk:tag',
        'constraining message': 'constraint_message',
        'constraint message': 'constraint_message',
        'control::appearance': 'appearance',
        'control::autoplay': 'autoplay',
        'control::jr:count': 'repeat_count',
        'control::rows': 'rows',
        'count': 'repeat_count',
        'image': 'media::image',
        'jr:count': 'repeat_count',
        'noAppErrorString': 'no_app_error_string',
        'readonly': 'read_only',
        'relevance': 'relevant',
        'required message': 'required_message',
        'requiredMsg': 'required_message',
        'save_to': 'bind::entities:saveto',
        'tag': 'name',
        'value': 'name',
        'video': 'media::video',
    }
    for alias, column in expected.items():
        assert survey_header_columns[alias] == column
    assert all(isinstance(val, str) for val in survey_header_columns.values())


def test_settings_header_aliases():
    expected = {
        'form_id': 'id_string',
        'set form id': 'id_string',
        'set form title': 'form_title',
        'title': 'form_title',
    }
    for alias, column in expected.items():
        assert settings_header_columns[alias] == column
    assert all(
        isinstance(val, str) for val in settings_header_columns.values()
    )
