# coding: utf-8
import json
from copy import deepcopy

import pytest
import pyxform
from lxml import etree

from formpack import FormPack, constants
from .fixtures import build_fixture


def test_fixture_has_translations():
    """
    restauraunt_profile@v2 has two translations
    """

    title, schemas, submissions = build_fixture('restaurant_profile')
    fp = FormPack(schemas, title)
    assert len(fp[1].translations) == 2


def test_to_dict():
    schema = build_fixture('restaurant_profile')[1][2]
    _copy = deepcopy(schema)
    fp = FormPack([schema], 'title')
    original_content = _copy['content']
    new_content = fp[0].to_dict()
    assert original_content == new_content


def test_to_xml():
    """
    at the very least, version.to_xml() does not fail
    """
    title, schemas, submissions = build_fixture('restaurant_profile')
    fp = FormPack(schemas, title)
    for version in fp.versions.keys():
        fp.versions[version].to_xml()
    # TODO: test output matches what is expected


def test_to_xml_fails_when_question_has_null_label():
    # previously, this form would trigger a confusing error from pyxform:
    #  - Exception: (<type 'NoneType'>, None)

    # it occurs when a named translation has a <NoneType> value
    # (empty strings are OK)
    fp = FormPack(
        {
            'content': {
                'survey': [
                    {
                        'type': 'note',
                        'name': 'n1',
                        'label': [None],
                    },
                ],
                'translations': ['NamedTranslation'],
                'translated': ['label'],
            }
        },
        id_string='sdf',
    )

    with pytest.raises(
        pyxform.errors.PyXFormError,
        match="^The survey element named 'n1' has no label or hint.$",
    ):
        fp[0].to_xml()


def test_to_xml_omits_empty_group_labels():
    fp = FormPack(
        {
            'content': {
                'survey': [
                    {'type': 'begin_group', 'name': 'group1'},
                    {'type': 'note', 'name': 'n1', 'label': ['n1 in group1']},
                    {'type': 'end_group'},  # group1
                    {'type': 'begin_group', 'name': 'group2', 'label': ['']},
                    {'type': 'begin_group', 'name': 'group3', 'label': [None]},
                    {
                        'type': 'note',
                        'name': 'n2',
                        'label': ['n2 in group2/group3'],
                    },
                    {'type': 'end_group'},  # group3
                    {'type': 'end_group'},  # group2
                ],
                'translations': ['NamedTranslation'],
                'translated': ['label'],
            }
        },
        id_string='unlabeled_groups',
    )
    xml = fp[0].to_xml()
    assert '''<label ref="jr:itext('/data/group1:label')"/>''' not in xml
    assert '''<label ref="jr:itext('/data/group2:label')"/>''' not in xml
    assert '''<label ref="jr:itext('/data/group2/group3:label')"/>''' not in xml


def test_to_xml_accepts_columns_appearing_after_100_rows():
    survey = [
        {'type': 'text', 'name': f'q{i}', 'label': [f'Q{i}']}
        for i in range(101)
    ]
    survey.append(
        {'type': 'text', 'name': 'last', 'label': ['Last'], 'hint': ['A hint']}
    )
    fp = FormPack(
        {
            'content': {
                'survey': survey,
                'translations': [None],
                'translated': ['label', 'hint'],
            }
        },
        id_string='late_column',
    )
    assert '<hint>A hint</hint>' in fp[0].to_xml()


def test_to_xml_keeps_languages_when_one_is_unnamed():
    def get_xml(**question):
        return FormPack(
            {
                'content': {
                    'survey': [{'type': 'text', 'name': 'q1', **question}],
                    'translations': ['English (en)', 'French (fr)', None],
                    'translated': list(question),
                }
            },
            id_string='unnamed_language',
        )[0].to_xml()

    xml = get_xml(label=['Hello', 'Bonjour', 'Hola'])
    for label in ('Hello', 'Bonjour', 'Hola'):
        assert f'<value>{label}</value>' in xml

    # Some questions may not be translated in the unnamed language
    xml = get_xml(label=['Hello', 'Bonjour', None], hint=[None, None, 'Hint'])
    for label in ('Hello', 'Bonjour'):
        assert f'<value>{label}</value>' in xml
    assert '<hint>Hint</hint>' in xml


def test_to_xml_with_reference_geometry():
    fp = FormPack(
        {
            'content': {
                'survey': [
                    {
                        'type': 'geopoint',
                        'name': 'point',
                        'label': ['Point'],
                        'parameters': 'reference-geometry=regions',
                    },
                    {
                        'type': 'begin_repeat',
                        'name': 'buildings',
                        'label': ['Buildings'],
                    },
                    {
                        'type': 'geoshape',
                        'name': 'shape',
                        'label': ['Shape'],
                        'parameters': 'reference-geometry=${buildings}',
                    },
                    {'type': 'end_repeat'},
                ],
                'choices': [
                    {
                        'list_name': 'regions',
                        'name': 'r1',
                        'label': ['Region 1'],
                        'geometry': '1.0 2.0 0 0',
                    },
                ],
                'translations': [None],
                'translated': ['label'],
            }
        },
        id_string='reference_geometry',
    )
    root = etree.fromstring(fp[0].to_xml().encode())

    def get_nodeset(xpath):
        (itemset,) = root.xpath(
            f'//*[local-name()="input"][@ref="{xpath}"]'
            '/*[local-name()="itemset"]'
        )
        return itemset.get('nodeset')

    assert get_nodeset('/data/point') == "instance('regions')/root/item"
    assert get_nodeset('/data/buildings/shape') == (
        "/data/buildings[./geometry != '']"
    )


from formpack.schema.datadef import FormGroup


def test_groups_disabled():
    scontent = {
        'content': {
            'survey': [
                {'type': 'text', 'name': 'n1', 'label': ['aa']},
                {'type': 'begin_group', 'name': 'nada'},
                {'type': 'note', 'name': 'n2', 'label': ['ab']},
                {'type': 'end_group'},
            ],
            'translations': ['en'],
            'translated': ['label'],
        }
    }

    (ga, gz) = [scontent['content']['survey'][nn] for nn in [1, 3]]
    # verify that "ga" and "gz" variables point to group begin/end
    assert ga['type'] == 'begin_group'
    assert gz['type'] == 'end_group'
    assert ga.get('disabled') == gz.get('disabled') == None

    # verify values before setting "disabled=TRUE"
    fp = FormPack(scontent, id_string='xx')
    section = next(iter(fp[0].sections.values()))
    # only(?) way to access groups is in the hierarchy of a child question
    n2_parent = section.fields['n2'].hierarchy[-2]
    assert isinstance(n2_parent, FormGroup)
    assert n2_parent.name == 'nada'
    assert 'nada' in fp[0].to_xml()

    ga['disabled'] = gz['disabled'] = 'TRUE'
    fp = FormPack(scontent, id_string='xx')
    section = next(iter(fp[0].sections.values()))
    n2_parent = section.fields['n2'].hierarchy[-2]
    # n2_parent is a "<FormSection name='submissions'>"
    # test opposite of what's tested above--
    assert not isinstance(n2_parent, FormGroup)
    assert n2_parent.name != 'nada'
    assert 'nada' not in fp[0].to_xml()


def test_disabled_questions_ignored():
    scontent = {
        'content': {
            'survey': [
                {'type': 'note', 'name': 'n1', 'label': ['aa']},
                {
                    'type': 'text',
                    'name': 'q2',
                    'label': ['bb'],
                },
            ],
            'translations': ['en'],
            'translated': ['label'],
        }
    }
    qq = scontent['content']['survey'][1]

    fp = FormPack(scontent, id_string='xx')
    s1_fields = [ss for ss in fp[0].sections.values()][0].fields
    assert 'q2' in s1_fields

    qq['disabled'] = True
    fp = FormPack(scontent, id_string='xx')
    s1_fields = [ss for ss in fp[0].sections.values()][0].fields
    assert 'q2' not in s1_fields

    qq['disabled'] = 'true'
    fp = FormPack(scontent, id_string='xx')
    s1_fields = [ss for ss in fp[0].sections.values()][0].fields
    assert 'q2' not in s1_fields

    qq['disabled'] = 'FALSE'
    fp = FormPack(scontent, id_string='xx')
    s1_fields = [ss for ss in fp[0].sections.values()][0].fields
    assert 'q2' in s1_fields


def test_missing_choice_list_breaks():
    with pytest.raises(KeyError):
        scontent = {
            'content': {
                'survey': [
                    {'type': 'select_one dogs', 'name': 'q1', 'label': ['aa']},
                ],
                'translations': ['en'],
                'translated': ['label'],
            }
        }
        fp = FormPack(scontent, id_string='xx')


def test_commented_out_missing_choice_list_does_not_break():
    scontent = {
        'content': {
            'survey': [
                {
                    'type': 'select_one dogs',
                    'name': 'q1',
                    'disabled': 'TRUE',
                    'label': ['aa'],
                },
            ],
            'translations': ['en'],
            'translated': ['label'],
        }
    }
    fp = FormPack(scontent, id_string='xx')


def test_null_untranslated_labels():
    content = json.loads(
        '''
        {
          "translations": [
            "arabic",
            null
          ],
          "choices": [
            {
              "list_name": "aid_types",
              "name": "1",
              "label": [
                "سلل غذائية",
                null
              ]
            },
            {
              "list_name": "aid_types",
              "name": "2",
              "label": [
                "سلل شتوية",
                null
              ]
            },
            {
              "list_name": "aid_types",
              "name": "3",
              "label": [
                "سلل زراعية",
                null
              ]
            },
            {
              "list_name": "aid_types",
              "name": "4",
              "label": [
                "قسائم",
                null
              ]
            },
            {
              "list_name": "aid_types",
              "name": "5",
              "label": [
                "أخرى",
                null
              ]
            }
          ],
          "survey": [
            {
              "select_from_list_name": "aid_types",
              "name": "what_aid_do_you_receive",
              "required": true,
              "label": [
                "إذا كان نعم ماهي المساعدات التي تتلقاها؟",
                null
              ],
              "type": "select_multiple"
            }
          ],
          "translated": [
            "hint",
            "label"
          ]
        }
    '''
    )
    fp = FormPack({'content': content}, id_string='arabic_and_null')
    fields = fp.get_fields_for_versions()
    field = fields[0]
    assert len(fields) == 1
    expected_arabic_labels = [
        'إذا كان نعم ماهي المساعدات التي تتلقاها؟',
        'إذا كان نعم ماهي المساعدات التي تتلقاها؟/سلل غذائية',
        'إذا كان نعم ماهي المساعدات التي تتلقاها؟/سلل شتوية',
        'إذا كان نعم ماهي المساعدات التي تتلقاها؟/سلل زراعية',
        'إذا كان نعم ماهي المساعدات التي تتلقاها؟/قسائم',
        'إذا كان نعم ماهي المساعدات التي تتلقاها؟/أخرى',
    ]
    arabic_labels = field.get_labels('arabic')
    assert arabic_labels == expected_arabic_labels
    untranslated_labels = field.get_labels(constants.UNTRANSLATED)
    question_names = field.get_labels(constants.UNSPECIFIED_TRANSLATION)
    assert untranslated_labels == question_names


def test_get_fields_for_versions_returns_unique_fields():
    """
    As described in #127, `get_field_for_versions()` would return identical
    fields multiple times. This is was a failing test to reproduce that issue
    """
    fp = FormPack(
        [
            {
                'content': {
                    'survey': [
                        {'name': 'hey', 'type': 'image'},
                        {'name': 'two', 'type': 'image'},
                    ]
                },
                'version': 'vRR7hH6SxTupvtvCqu7n5d',
            },
            {
                'content': {
                    'survey': [
                        {'name': 'one', 'type': 'image'},
                        {'name': 'two', 'type': 'image'},
                    ]
                },
                'version': 'vA8xs9JVi8aiSfypLgyYW2',
            },
            {
                'content': {
                    'survey': [
                        {'name': 'one', 'type': 'image'},
                        {'name': 'two', 'type': 'image'},
                    ]
                },
                'version': 'vNqgh8fJqyjFk6jgiCk4rn',
            },
        ]
    )
    fields = fp.get_fields_for_versions(fp.versions)
    field_names = [field.name for field in fields]
    assert sorted(field_names) == ['hey', 'one', 'two']


def test_get_fields_for_versions_returns_all_fields_with_repeat_groups():
    """
    Test for #275 to ensure that all repeat groups across versions are included
    especially if the question names remain the same and only the group name
    changes
    """
    fp = FormPack(
        [
            {
                'content': {
                    'survey': [
                        {'name': 'old_name', 'type': 'begin_repeat'},
                        {'name': 'one', 'type': 'image'},
                        {'name': 'two', 'type': 'image'},
                        {'type': 'end_repeat'},
                    ]
                },
                'version': 'vRR7hH6SxTupvtvCqu7n5d',
            },
            {
                'content': {
                    'survey': [
                        {'name': 'new_name', 'type': 'begin_repeat'},
                        {'name': 'one', 'type': 'image'},
                        {'name': 'two', 'type': 'image'},
                        {'type': 'end_repeat'},
                    ]
                },
                'version': 'vA8xs9JVi8aiSfypLgyYW2',
            },
        ]
    )
    fields = fp.get_fields_for_versions(fp.versions)
    field_and_section_names = [
        (field.name, field.section.name) for field in fields
    ]
    assert field_and_section_names == [
        ('one', 'new_name'),
        ('two', 'new_name'),
        ('one', 'old_name'),
        ('two', 'old_name'),
    ]


def test_get_fields_for_versions_returns_newest_of_fields_with_same_name():
    schemas = [
        {
            'version': 'v1',
            'content': {
                'survey': [
                    {
                        'name': 'constant_question_name',
                        'type': 'select_one choice',
                        'label': 'first version question label',
                        'hxl': '#first_version_hxl',
                    },
                ],
                'choices': [
                    {
                        'list_name': 'choice',
                        'name': 'constant_choice_name',
                        'label': 'first version choice label',
                    },
                ],
            },
        },
        {
            'version': 'v2',
            'content': {
                'survey': [
                    {
                        'name': 'constant_question_name',
                        'type': 'select_one choice',
                        'label': 'second version question label',
                        'hxl': '#second_version_hxl',
                    },
                ],
                'choices': [
                    {
                        'list_name': 'choice',
                        'name': 'constant_choice_name',
                        'label': 'second version choice label',
                    }
                ],
            },
        },
    ]
    fp = FormPack(schemas)
    fields = fp.get_fields_for_versions(fp.versions)
    # The first and only field returned should be a copy of the first
    # field of the first section of the last version
    assert len(fields) == 1
    field = fields[0]
    assert field.tags == ['hxl:#second_version_hxl']
    assert len(field.choice.options.keys()) == 1
    assert (
        field.choice.options['constant_choice_name']['labels'][None]
        == 'second version choice label'
    )
    assert (
        field.choice.options['constant_choice_name']['name']
        == 'constant_choice_name'
    )


def test_get_fields_for_versions_returns_all_choices():
    schemas = [
        {
            'version': 'v1',
            'content': {
                'survey': [
                    {
                        'name': 'constant_question_name',
                        'type': 'select_one choice',
                        'label': 'first version question label',
                    },
                ],
                'choices': [
                    {
                        'list_name': 'choice',
                        'name': 'first_version_choice_name',
                        'label': 'first version choice label',
                    },
                ],
            },
        },
        {
            'version': 'v2',
            'content': {
                'survey': [
                    {
                        'name': 'constant_question_name',
                        'type': 'select_one choice',
                        'label': 'second version question label',
                    },
                ],
                'choices': [
                    {
                        'list_name': 'choice',
                        'name': 'second_version_choice_name',
                        'label': 'second version choice label',
                    }
                ],
            },
        },
    ]
    fp = FormPack(schemas)
    fields = fp.get_fields_for_versions(fp.versions)
    choice_names = fields[0].choice.options.keys()
    assert 'first_version_choice_name' in choice_names
    assert 'second_version_choice_name' in choice_names


def test_field_position_with_multiple_versions():
    title, schemas, submissions = build_fixture(
        'field_position_with_multiple_versions'
    )
    fp = FormPack(schemas, title)

    all_fields = fp.get_fields_for_versions(fp.versions.keys())
    expected = [
        'City',
        'Firstname',
        'Lastname',
        'Gender',
        'Age',
        'Fullname',
    ]
    field_names = [field.name for field in all_fields]
    assert len(all_fields) == 6
    assert field_names == expected


def test_fields_for_versions_list_index_out_of_range():
    title, schemas, submissions = build_fixture(
        'fields_for_versions_list_index_out_of_range'
    )
    fp = FormPack(schemas, title)
    all_fields = fp.get_fields_for_versions(fp.versions.keys())
    expected = [
        'one',
        'third',
        'first_but_not_one',
    ]
    field_names = [field.name for field in all_fields]
    assert len(all_fields) == 3
    assert field_names == expected


def test_move_field_between_non_repeating_groups():
    """
    Ensure a field that get moved in and out of non-repeating groups at the same level
    is recognized as the same field and previous xpaths are stored
    """
    fp = FormPack(
        [
            {
                'content': {
                    'survey': [
                        {'name': 'group1', 'type': 'begin_group'},
                        {'name': 'q1', 'type': 'text'},
                        {'type': 'end_group'},
                    ]
                },
                'version': 'v1',
            },
            # move question out of group
            {
                'content': {
                    'survey': [
                        {'name': 'q1', 'type': 'text'},
                    ]
                },
                'version': 'v2',
            },
            # add question to different group
            {
                'content': {
                    'survey': [
                        {'name': 'group2', 'type': 'begin_group'},
                        {'name': 'q1', 'type': 'text'},
                        {'type': 'end_group'},
                    ]
                },
                'version': 'v3',
            },
        ]
    )
    fields = fp.get_fields_for_versions(fp.versions)
    field_and_section_names = [
        (field.name, field.section.name) for field in fields
    ]
    assert field_and_section_names == [
        ('q1', 'Submissions'),
    ]
    field = fields[0]
    assert field.path == 'group2/q1'
    assert list(field.previous_xpaths) == ['q1', 'group1/q1']


def test_move_field_between_repeating_groups():
    """
    Ensure a field that get moved in and out of repeating groups at the same level
    is treated as a new field each time
    """
    fp = FormPack(
        [
            {
                'content': {
                    'survey': [
                        {'name': 'group1', 'type': 'begin_repeat'},
                        {'name': 'q1', 'type': 'text'},
                        {'type': 'end_repeat'},
                    ]
                },
                'version': 'v1',
            },
            # move question out of group
            {
                'content': {
                    'survey': [
                        {'name': 'q1', 'type': 'text'},
                    ]
                },
                'version': 'v2',
            },
            # add question back to repeating group, within a non-repeating group
            {
                'content': {
                    'survey': [
                        {'name': 'group1', 'type': 'begin_repeat'},
                        {'name': 'inner_group', 'type': 'begin_group'},
                        {'name': 'q1', 'type': 'text'},
                        {'type': 'end_group'},
                        {'type': 'end_repeat'},
                    ]
                },
                'version': 'v3',
            },
        ]
    )
    fields = fp.get_fields_for_versions(fp.versions)
    field_and_section_names = [
        (field.name, field.section.name) for field in fields
    ]
    assert field_and_section_names == [
        ('q1', 'group1'),
        ('q1', 'Submissions'),
    ]
    grouped_field = fields[0]
    assert grouped_field.path == 'group1/inner_group/q1'
    assert list(grouped_field.previous_xpaths) == ['group1/q1']
    top_level_field = fields[1]
    assert top_level_field.path == 'q1'
    assert list(top_level_field.previous_xpaths) == []
