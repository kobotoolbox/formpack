# coding: utf-8
import contextlib
import io
import json
import uuid
import warnings
import pathlib
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import OrderedDict
from dateutil import parser
from ddt import ddt, data
from io import BytesIO, TextIOWrapper
from unittest.mock import patch
from textwrap import dedent
from zipfile import ZipFile

import openpyxl
import pytest

from formpack import FormPack
from formpack.constants import UNTRANSLATED
from formpack.errors import TranslationError
from formpack.reporting.export import Export
from formpack.schema import FormSection
from formpack.schema.fields import (
    ValidationStatusCopyField,
    IdCopyField,
)
from formpack.utils.iterator import get_first_occurrence
from .fixtures import build_fixture, open_fixture_file

customer_satisfaction = build_fixture('customer_satisfaction')
restaurant_profile = build_fixture('restaurant_profile')


@contextlib.contextmanager
def TempDir():
    """ A small helper to avoid needing the entire path.py library """
    with tempfile.TemporaryDirectory() as d:
        yield pathlib.Path(d)


class TestFormPackExport(unittest.TestCase):
    maxDiff = None

    def assertTextEqual(self, text1, text2):
        self.assertEqual(dedent(text1).strip(), dedent(text2).strip())

    def test_generator_export(self):

        title, schemas, submissions = customer_satisfaction

        forms = FormPack(schemas, title)
        export = forms.export().to_dict(submissions)
        expected = OrderedDict(
            {
                'Customer Satisfaction': {
                    'fields': ['restaurant_name', 'customer_enjoyment'],
                    'data': [
                        ['Felipes', 'yes'],
                        ['Dunkin Donuts', 'no'],
                        ['McDonalds', 'no'],
                    ],
                }
            }
        )

        self.assertEqual(export, expected)

    def test_generator_export_labels_without_translations(self):

        title, schemas, submissions = customer_satisfaction
        fp = FormPack(schemas, title)

        self.assertEqual(len(fp[0].translations), 1)

        export = fp.export(lang=UNTRANSLATED).to_dict(submissions)
        expected = OrderedDict(
            {
                'Customer Satisfaction': {
                    'fields': [
                        'Restaurant name',
                        'Did you enjoy your dining experience?',
                    ],
                    'data': [
                        ['Felipes', 'Yes'],
                        ['Dunkin Donuts', 'No'],
                        ['McDonalds', 'No'],
                    ],
                }
            }
        )

        self.assertDictEqual(export, expected)

    def test_generator_export_translation_headers(self):

        title, schemas, submissions = restaurant_profile
        fp = FormPack(schemas, title)

        self.assertEqual(len(fp.versions), 4)
        self.assertEqual(len(fp[1].translations), 2)

        # by default, exports use the question 'name' attribute
        headers = fp.export(versions=0).to_dict(submissions)[
            'Restaurant profile'
        ]['fields']
        self.assertEqual(
            headers,
            [
                'restaurant_name',
                'location',
                '_location_latitude',
                '_location_longitude',
                '_location_altitude',
                '_location_precision',
            ],
        )

        # the first translation in the list is the translation that
        # appears first in the column list. in this case, 'label::english'
        translations = fp[1].translations
        export = fp.export(lang=translations[0], versions=1)
        data = export.to_dict(submissions)
        headers = data['Restaurant profile']['fields']
        self.assertEqual(
            headers,
            [
                'restaurant name',
                'location',
                '_location_latitude',
                '_location_longitude',
                '_location_altitude',
                '_location_precision',
            ],
        )

        export = fp.export(lang=translations[1], versions=1)
        data = export.to_dict(submissions)
        headers = data['Restaurant profile']['fields']
        self.assertEqual(
            headers,
            [
                'nom du restaurant',
                'lieu',
                '_lieu_latitude',
                '_lieu_longitude',
                '_lieu_altitude',
                '_lieu_precision',
            ],
        )

        # TODO: make a separate test to test to test __getitem__
        export = fp.export(lang=UNTRANSLATED, versions='rpv1')
        data = export.to_dict(submissions)
        headers = data['Restaurant profile']['fields']
        self.assertEqual(
            headers,
            [
                'restaurant name',
                'location',
                '_location_latitude',
                '_location_longitude',
                '_location_altitude',
                '_location_precision',
            ],
        )

    def test_export_with_choice_lists(self):

        title, schemas, submissions = restaurant_profile

        fp = FormPack(schemas, title)
        self.assertEqual(len(fp[1].translations), 2)
        # by default, exports use the question 'name' attribute
        options = {'versions': 'rpV3'}

        export = fp.export(**options).to_dict(submissions)['Restaurant profile']
        self.assertEqual(
            export['fields'],
            [
                'restaurant_name',
                'location',
                '_location_latitude',
                '_location_longitude',
                '_location_altitude',
                '_location_precision',
                'eatery_type',
            ],
        )
        self.assertEqual(
            export['data'],
            [
                [
                    'Taco Truck',
                    '13.42 -25.43',
                    '13.42',
                    '-25.43',
                    '',
                    '',
                    'takeaway',
                ],
                [
                    'Harvest',
                    '12.43 -24.53',
                    '12.43',
                    '-24.53',
                    '',
                    '',
                    'sit_down',
                ],
            ],
        )

        # if a language is passed, fields with available translations
        # are translated into that language
        options['lang'] = fp[1].translations[0]
        export = fp.export(**options).to_dict(submissions)['Restaurant profile']
        self.assertEqual(
            export['data'],
            [
                [
                    'Taco Truck',
                    '13.42 -25.43',
                    '13.42',
                    '-25.43',
                    '',
                    '',
                    'take-away',
                ],
                [
                    'Harvest',
                    '12.43 -24.53',
                    '12.43',
                    '-24.53',
                    '',
                    '',
                    'sit down',
                ],
            ],
        )

        options['lang'] = fp[1].translations[1]
        export = fp.export(**options).to_dict(submissions)['Restaurant profile']
        self.assertEqual(
            export['data'],
            [
                [
                    'Taco Truck',
                    '13.42 -25.43',
                    '13.42',
                    '-25.43',
                    '',
                    '',
                    'avec vente à emporter',
                ],
                [
                    'Harvest',
                    '12.43 -24.53',
                    '12.43',
                    '-24.53',
                    '',
                    '',
                    'traditionnel',
                ],
            ],
        )

    def test_headers_of_group_exports(self):
        title, schemas, submissions = build_fixture('grouped_questions')
        fp = FormPack(schemas, title)
        options = {'versions': 'gqs'}

        # by default, groups are stripped.
        export = fp.export(**options).to_dict(submissions)
        headers = export['Grouped questions']['fields']
        self.assertEqual(
            headers, ['q1', 'g1q1', 'g1sg1q1', 'g1q2', 'g2q1', 'qz']
        )

    def test_headers_of_translated_group_exports(self):
        title, schemas, submissions = build_fixture('grouped_translated')
        fp = FormPack(schemas, title)
        options = {
            'versions': 'grouped_translated_v1',
            'hierarchy_in_labels': True,
        }
        english_export = fp.export(lang='English', **options).to_dict(
            submissions
        )
        self.assertEqual(
            english_export[title]['fields'],
            [
                'start',
                'end',
                'External Characteristics/What kind of symmetry do you have?',
                'External Characteristics/What kind of symmetry do you have?/Spherical',
                'External Characteristics/What kind of symmetry do you have?/Radial',
                'External Characteristics/What kind of symmetry do you have?/Bilateral',
                'External Characteristics/How many segments does your body have?',
                'Do you have body fluids that occupy intracellular space?',
                'Do you descend from an ancestral unicellular organism?',
            ],
        )
        spanish_export = fp.export(lang='Español', **options).to_dict(
            submissions
        )
        self.assertEqual(
            spanish_export[title]['fields'],
            [
                'start',
                'end',
                'Características externas/¿Qué tipo de simetría tiene?',
                'Características externas/¿Qué tipo de simetría tiene?/Esférico',
                'Características externas/¿Qué tipo de simetría tiene?/Radial',
                'Características externas/¿Qué tipo de simetría tiene?/Bilateral',
                'Características externas/¿Cuántos segmentos tiene tu cuerpo?',
                '¿Tienes fluidos corporales que ocupan espacio intracelular?',
                '¿Desciende de un organismo unicelular ancestral?',
            ],
        )

    def assertDictEquals(self, arg1, arg2):
        _j = lambda arg: json.dumps(arg, indent=4, sort_keys=True)
        assert _j(arg1) == _j(arg2)

    def test_submissions_of_group_exports(self):
        title, schemas, submissions = build_fixture('grouped_questions')
        fp = FormPack(schemas, title)
        options = {'versions': 'gqs'}

        export = fp.export(**options).to_dict(submissions)['Grouped questions']
        self.assertDictEquals(
            export['fields'], ['q1', 'g1q1', 'g1sg1q1', 'g1q2', 'g2q1', 'qz']
        )
        self.assertDictEquals(
            export['data'],
            [
                [
                    'respondent1\'s r1',
                    'respondent1\'s r2',
                    'respondent1\'s r2.5',
                    'respondent1\'s r2.75 :)',
                    'respondent1\'s r3',
                    'respondent1\'s r4',
                ],
                [
                    'respondent2\'s r1',
                    'respondent2\'s r2',
                    'respondent2\'s r2.5',
                    'respondent2\'s r2.75 :)',
                    'respondent2\'s r3',
                    'respondent2\'s r4',
                ],
            ],
        )

        options['hierarchy_in_labels'] = '/'
        export = fp.export(**options).to_dict(submissions)['Grouped questions']
        self.assertDictEquals(
            export['fields'],
            ['q1', 'g1/g1q1', 'g1/sg1/g1sg1q1', 'g1/g1q2', 'g2/g2q1', 'qz'],
        )
        self.assertDictEquals(
            export['data'],
            [
                [
                    'respondent1\'s r1',
                    'respondent1\'s r2',
                    'respondent1\'s r2.5',
                    'respondent1\'s r2.75 :)',
                    'respondent1\'s r3',
                    'respondent1\'s r4',
                ],
                [
                    'respondent2\'s r1',
                    'respondent2\'s r2',
                    'respondent2\'s r2.5',
                    'respondent2\'s r2.75 :)',
                    'respondent2\'s r3',
                    'respondent2\'s r4',
                ],
            ],
        )

    def test_translations_labels_mismatch(self):
        title, schemas, submissions = build_fixture(
            'translations_labels_mismatch'
        )
        with self.assertRaises(TranslationError):
            FormPack(schemas, title)

    def test_translations_with_select_multiple_from_file(self):
        """
        Make sure that exports do not crash if `select_multiple_from_file` is
        used in a multi-language form. See #322
        """

        title, schemas, submissions = restaurant_profile

        # Add a `select_multiple_from_file` question to existing `rpV4` schema
        assert schemas[-1]['version'] == 'rpV4'
        schemas[-1]['content']['survey'].append(
            {
                'type': 'select_multiple_from_file suppliers.csv',
                'name': 'suppliers',
                'label::english': 'suppliers',
                'label::french': 'fournisseurs',
            }
        )
        fp = FormPack(schemas[-1:], title)

        # Expect that a `file` column has been added; see
        # `test_expand_content.test_expand_select_x_from_file()`
        assert (
            fp.versions['rpV4'].schema['content']['survey'][-1]['file']
            == 'suppliers.csv'
        )

        # Feed this schema with `file` back into formpack again
        fp = FormPack([fp.versions['rpV4'].schema], title)

        # At this point, issue #322 would have already caused
        # `TranslationError: Mismatched labels and translations`, but perform a
        # simple export anyway, adding a response for `suppliers`
        submissions[-1]['suppliers'] = 'SFG Ocsys'
        export = fp.export(versions=fp.versions)
        actual_dict = export.to_dict(submissions)
        assert actual_dict['Restaurant profile']['fields'][-1] == 'suppliers'
        assert actual_dict['Restaurant profile']['data'][-1][-1] == 'SFG Ocsys'

    def test_simple_nested_grouped_repeatable(self):
        title, schemas, submissions = build_fixture(
            'simple_nested_grouped_repeatable'
        )
        fp = FormPack(schemas, title)
        options = {'versions': fp.versions}
        export = fp.export(**options)
        actual_dict = export.to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Simple nested grouped repeatable',
                    {'data': [[1], [2]], 'fields': ['_index']},
                ),
                (
                    'cities',
                    {
                        'data': [
                            [1, 'Simple nested grouped repeatable', 1],
                            [2, 'Simple nested grouped repeatable', 2],
                        ],
                        'fields': [
                            '_index',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                    },
                ),
                (
                    'respondents',
                    {
                        'data': [
                            ['Caesar', '', 'cities', 1],
                            ['Augustus', '', 'cities', 1],
                            ['Caesar', '55', 'cities', 2],
                            ['Augustus', '75', 'cities', 2],
                        ],
                        'fields': [
                            'respondent_name',
                            'respondent_age',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                    },
                ),
                (
                    'items',
                    {
                        'data': [
                            ['Sword', 'cities', 2],
                            ['Thrown', 'cities', 2],
                        ],
                        'fields': [
                            'item',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                    },
                ),
            ]
        )

        assert 4 == len(actual_dict)
        assert expected_dict == actual_dict

        with TempDir() as d:
            xls = d / 'foo.xlsx'
            export.to_xlsx(xls, submissions)
            assert xls.is_file()

    def test_repeats(self):
        title, schemas, submissions = build_fixture('grouped_repeatable')
        fp = FormPack(schemas, title)
        options = {'versions': 'rgv1'}
        export = fp.export(**options).to_dict(submissions)
        self.assertEqual(
            export,
            OrderedDict(
                [
                    (
                        'Household survey with repeatable groups',
                        {
                            'fields': [
                                'start',
                                'end',
                                'household_location',
                                '_index',
                            ],
                            'data': [
                                [
                                    '2016-03-14T14:15:48.000-04:00',
                                    '2016-03-14T14:18:35.000-04:00',
                                    'montreal',
                                    1,
                                ],
                                [
                                    '2016-03-14T14:14:10.000-04:00',
                                    '2016-03-14T14:15:48.000-04:00',
                                    'marseille',
                                    2,
                                ],
                                [
                                    '2016-03-14T14:13:53.000-04:00',
                                    '2016-03-14T14:14:10.000-04:00',
                                    'rocky mountains',
                                    3,
                                ],
                                [
                                    '2016-03-14T14:12:54.000-04:00',
                                    '2016-03-14T14:13:53.000-04:00',
                                    'toronto',
                                    4,
                                ],
                                [
                                    '2016-03-14T14:18:35.000-04:00',
                                    '2016-03-14T15:19:20.000-04:00',
                                    'new york',
                                    5,
                                ],
                                [
                                    '2016-03-14T14:11:25.000-04:00',
                                    '2016-03-14T14:12:03.000-04:00',
                                    'boston',
                                    6,
                                ],
                            ],
                        },
                    ),
                    (
                        'houshold_member_repeat',
                        {
                            'fields': [
                                'household_member_name',
                                '_parent_table_name',
                                '_parent_index',
                            ],
                            'data': [
                                [
                                    'peter',
                                    'Household survey with repeatable groups',
                                    1,
                                ],
                                [
                                    'kyle',
                                    'Household survey with repeatable groups',
                                    2,
                                ],
                                [
                                    'linda',
                                    'Household survey with repeatable groups',
                                    2,
                                ],
                                [
                                    'morty',
                                    'Household survey with repeatable groups',
                                    3,
                                ],
                                [
                                    'tony',
                                    'Household survey with repeatable groups',
                                    4,
                                ],
                                [
                                    'mary',
                                    'Household survey with repeatable groups',
                                    4,
                                ],
                                [
                                    'emma',
                                    'Household survey with repeatable groups',
                                    5,
                                ],
                                [
                                    'parker',
                                    'Household survey with repeatable groups',
                                    5,
                                ],
                                [
                                    'amadou',
                                    'Household survey with repeatable groups',
                                    6,
                                ],
                                [
                                    'esteban',
                                    'Household survey with repeatable groups',
                                    6,
                                ],
                                [
                                    'suzie',
                                    'Household survey with repeatable groups',
                                    6,
                                ],
                                [
                                    'fiona',
                                    'Household survey with repeatable groups',
                                    6,
                                ],
                                [
                                    'phillip',
                                    'Household survey with repeatable groups',
                                    6,
                                ],
                            ],
                        },
                    ),
                ]
            ),
        )

    def test_select_one_legacy(self):
        title, schemas, submissions = build_fixture('select_one_legacy')
        fp = FormPack(schemas, title)
        options = {'versions': 'romev1'}
        export = fp.export(**options).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Your favourite Roman emperors',
                    {
                        'fields': [
                            'fav_emperor',
                        ],
                        'data': [
                            [
                                'julius',
                            ],
                            [
                                'augustus',
                            ],
                            [
                                'tiberius',
                            ],
                        ],
                    },
                )
            ]
        )
        self.assertEqual(export, expected_dict)

    def test_media_types_include_media_url(self):
        # need to make sure that filenames such as "another-julius 1).jpg"
        # don't break the export
        title, schemas, submissions = build_fixture('media_types')
        fp = FormPack(schemas, title)
        options = {'versions': 'romev1', 'include_media_url': True}
        export = fp.export(**options).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Media of your favourite Roman emperors',
                    {
                        'fields': [
                            'audit',
                            'audit_URL',
                            'fav_emperor',
                            'image_of_emperor',
                            'image_of_emperor_URL',
                            'another_image_of_emperor',
                            'another_image_of_emperor_URL',
                        ],
                        'data': [
                            [
                                'audit.csv',
                                'https://kc.kobo.org/media/original?media_file=/path/to/audit.csv',
                                'julius',
                                'julius.jpg',
                                'https://kc.kobo.org/media/original?media_file=/path/to/julius.jpg',
                                'another-julius 1).jpg',
                                'https://kc.kobo.org/media/original?media_file=/path/to/another-julius_1.jpg',
                            ],
                            [
                                'audit.csv',
                                'https://kc.kobo.org/media/original?media_file=/path/to/audit.csv',
                                'augustus',
                                'augustus.jpg',
                                'https://kc.kobo.org/media/original?media_file=/path/to/augustus.jpg',
                                '',
                                '',
                            ],
                            [
                                'audit.csv',
                                'https://kc.kobo.org/media/original?media_file=/path/to/audit.csv',
                                'tiberius',
                                'tiberius.jpg',
                                'Deleted',
                                '',
                                '',
                            ]
                        ],
                    },
                )
            ]
        )
        assert export == expected_dict

    def test_media_types_exclude_media_url(self):
        title, schemas, submissions = build_fixture('media_types')
        fp = FormPack(schemas, title)
        options = {'versions': 'romev1'}
        export = fp.export(**options).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Media of your favourite Roman emperors',
                    {
                        'fields': [
                            'audit',
                            'fav_emperor',
                            'image_of_emperor',
                            'another_image_of_emperor',
                        ],
                        'data': [
                            [
                                'audit.csv',
                                'julius',
                                'julius.jpg',
                                'another-julius 1).jpg',
                            ],
                            [
                                'audit.csv',
                                'augustus',
                                'augustus.jpg',
                                '',
                            ],
                            [
                                'audit.csv',
                                'tiberius',
                                'tiberius.jpg',
                                '',
                            ]
                        ],
                    },
                )
            ]
        )
        assert export == expected_dict

    def test_select_one_from_previous_answers(self):
        title, schemas, submissions = build_fixture(
            'select_one_from_previous_answers'
        )
        fp = FormPack(schemas, title)
        options = {'versions': 'romev1'}
        export = fp.export(**options).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Household survey with select_one from previous answers',
                    {
                        'fields': [
                            'Q1',
                            'Q4',
                            'Q5',
                            '_index',
                        ],
                        'data': [
                            [
                                '2',
                                'Julius Caesar',
                                'Gaius Octavius',
                                1,
                            ]
                        ],
                    },
                ),
                (
                    'FM',
                    {
                        'fields': [
                            'Q2',
                            'Q3',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            [
                                'Julius Caesar',
                                '53',
                                'Household survey with select_one from previous answers',
                                1,
                            ],
                            [
                                'Gaius Octavius',
                                '17',
                                'Household survey with select_one from previous answers',
                                1,
                            ],
                        ],
                    },
                ),
            ]
        )
        self.assertEqual(export, expected_dict)

    def test_select_one_from_previous_answers_xls_types(self):
        title, schemas, submissions = build_fixture(
            'select_one_from_previous_answers'
        )
        fp = FormPack(schemas, title)
        options = {'versions': 'romev1', 'xls_types_as_text': False}
        export = fp.export(**options).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Household survey with select_one from previous answers',
                    {
                        'fields': [
                            'Q1',
                            'Q4',
                            'Q5',
                            '_index',
                        ],
                        'data': [
                            [
                                2,
                                'Julius Caesar',
                                'Gaius Octavius',
                                1,
                            ]
                        ],
                    },
                ),
                (
                    'FM',
                    {
                        'fields': [
                            'Q2',
                            'Q3',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            [
                                'Julius Caesar',
                                53,
                                'Household survey with select_one from previous answers',
                                1,
                            ],
                            [
                                'Gaius Octavius',
                                17,
                                'Household survey with select_one from previous answers',
                                1,
                            ],
                        ],
                    },
                ),
            ]
        )
        self.assertEqual(export, expected_dict)

    def test_select_or_other(self):
        title, schemas, submissions = build_fixture('or_other')
        fp = FormPack(schemas, title)
        options = {'versions': 'romev1'}
        export = fp.export(**options).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Your favourite Roman emperors or other',
                    {
                        'fields': [
                            'fav_emperor',
                            'fav_emperor_other',
                            'fav_emperors',
                            'fav_emperors/julius',
                            'fav_emperors/augustus',
                            'fav_emperors/tiberius',
                            'fav_emperors/caligula',
                            'fav_emperors/other',
                            'fav_emperors_other',
                        ],
                        'data': [
                            [
                                'other',
                                'Nero',
                                'caligula other',
                                '0',
                                '0',
                                '0',
                                '1',
                                '1',
                                'Commodus',
                            ],
                            [
                                'augustus',
                                '',
                                'julius tiberius',
                                '1',
                                '0',
                                '1',
                                '0',
                                '0',
                                '',
                            ],
                            [
                                'other',
                                'Marcus Aurelius',
                                'julius augustus',
                                '1',
                                '1',
                                '0',
                                '0',
                                '0',
                                '',
                            ],
                        ],
                    },
                )
            ]
        )
        self.assertEqual(export, expected_dict)

    def test_nested_repeats_with_copy_fields(self):
        title, schemas, submissions = build_fixture('nested_grouped_repeatable')
        fp = FormPack(schemas, title)
        export_dict = fp.export(
            versions='bird_nests_v1',
            copy_fields=(IdCopyField, '_uuid', ValidationStatusCopyField),
        ).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Bird nest survey with nested repeatable groups',
                    {
                        'fields': [
                            'start',
                            'end',
                            '_id',
                            '_uuid',
                            '_validation_status',
                            '_index',
                        ],
                        'data': [
                            [
                                '2017-12-27T15:53:26.000-05:00',
                                '2017-12-27T15:58:20.000-05:00',
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                                1,
                            ],
                            [
                                '2017-12-27T15:58:20.000-05:00',
                                '2017-12-27T15:58:50.000-05:00',
                                124,
                                '790af158-7b24-4651-b584-27bf65b9e397',
                                'validation_status_not_approved',
                                2,
                            ],
                        ],
                    },
                ),
                (
                    'group_tree',
                    {
                        'fields': [
                            'What_kind_of_tree_is_this',
                            '_index',
                            '_parent_table_name',
                            '_parent_index',
                            '_submission__id',
                            '_submission__uuid',
                            '_submission__validation_status',
                        ],
                        'data': [
                            [
                                'pine',
                                1,
                                'Bird nest survey with nested repeatable groups',
                                1,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'spruce',
                                2,
                                'Bird nest survey with nested repeatable groups',
                                1,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'maple',
                                3,
                                'Bird nest survey with nested repeatable groups',
                                2,
                                124,
                                '790af158-7b24-4651-b584-27bf65b9e397',
                                'validation_status_not_approved',
                            ],
                        ],
                    },
                ),
                (
                    'group_nest',
                    {
                        'fields': [
                            'How_high_above_the_ground_is_the_nest',
                            'How_many_eggs_are_in_the_nest',
                            '_index',
                            '_parent_table_name',
                            '_parent_index',
                            '_submission__id',
                            '_submission__uuid',
                            '_submission__validation_status',
                        ],
                        'data': [
                            [
                                '13',
                                '3',
                                1,
                                'group_tree',
                                1,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                '15',
                                '1',
                                2,
                                'group_tree',
                                1,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                '10',
                                '2',
                                3,
                                'group_tree',
                                2,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                '23',
                                '1',
                                4,
                                'group_tree',
                                3,
                                124,
                                '790af158-7b24-4651-b584-27bf65b9e397',
                                'validation_status_not_approved',
                            ],
                        ],
                    },
                ),
                (
                    'group_egg',
                    {
                        'fields': [
                            'Describe_the_egg',
                            '_parent_table_name',
                            '_parent_index',
                            '_submission__id',
                            '_submission__uuid',
                            '_submission__validation_status',
                        ],
                        'data': [
                            [
                                'brown and speckled; medium',
                                'group_nest',
                                1,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'brown and speckled; large; cracked',
                                'group_nest',
                                1,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'light tan; small',
                                'group_nest',
                                1,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'cream-colored',
                                'group_nest',
                                2,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'reddish-brown; medium',
                                'group_nest',
                                3,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'reddish-brown; small',
                                'group_nest',
                                3,
                                123,
                                'f16d9a3f-0892-413e-81d4-758ab188ea0b',
                                'validation_status_approved',
                            ],
                            [
                                'grey and speckled',
                                'group_nest',
                                4,
                                124,
                                '790af158-7b24-4651-b584-27bf65b9e397',
                                'validation_status_not_approved',
                            ],
                        ],
                    },
                ),
            ]
        )
        self.assertEqual(export_dict, expected_dict)

    def test_nested_repeats(self):
        title, schemas, submissions = build_fixture('nested_grouped_repeatable')
        fp = FormPack(schemas, title)
        export_dict = fp.export(versions='bird_nests_v1').to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Bird nest survey with nested repeatable groups',
                    {
                        'fields': ['start', 'end', '_index'],
                        'data': [
                            [
                                '2017-12-27T15:53:26.000-05:00',
                                '2017-12-27T15:58:20.000-05:00',
                                1,
                            ],
                            [
                                '2017-12-27T15:58:20.000-05:00',
                                '2017-12-27T15:58:50.000-05:00',
                                2,
                            ],
                        ],
                    },
                ),
                (
                    'group_tree',
                    {
                        'fields': [
                            'What_kind_of_tree_is_this',
                            '_index',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            [
                                'pine',
                                1,
                                'Bird nest survey with nested repeatable groups',
                                1,
                            ],
                            [
                                'spruce',
                                2,
                                'Bird nest survey with nested repeatable groups',
                                1,
                            ],
                            [
                                'maple',
                                3,
                                'Bird nest survey with nested repeatable groups',
                                2,
                            ],
                        ],
                    },
                ),
                (
                    'group_nest',
                    {
                        'fields': [
                            'How_high_above_the_ground_is_the_nest',
                            'How_many_eggs_are_in_the_nest',
                            '_index',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            ['13', '3', 1, 'group_tree', 1],
                            ['15', '1', 2, 'group_tree', 1],
                            ['10', '2', 3, 'group_tree', 2],
                            ['23', '1', 4, 'group_tree', 3],
                        ],
                    },
                ),
                (
                    'group_egg',
                    {
                        'fields': [
                            'Describe_the_egg',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            ['brown and speckled; medium', 'group_nest', 1],
                            [
                                'brown and speckled; large; cracked',
                                'group_nest',
                                1,
                            ],
                            ['light tan; small', 'group_nest', 1],
                            ['cream-colored', 'group_nest', 2],
                            ['reddish-brown; medium', 'group_nest', 3],
                            ['reddish-brown; small', 'group_nest', 3],
                            ['grey and speckled', 'group_nest', 4],
                        ],
                    },
                ),
            ]
        )
        self.assertEqual(export_dict, expected_dict)

    def test_nested_repeats_with_xls_types(self):
        title, schemas, submissions = build_fixture('nested_grouped_repeatable')
        fp = FormPack(schemas, title)
        options = {'versions': 'bird_nests_v2', 'xls_types_as_text': False}
        export_dict = fp.export(**options).to_dict(submissions)
        expected_dict = OrderedDict(
            [
                (
                    'Bird nest survey with nested repeatable groups',
                    {
                        'fields': ['start', 'end', '_index'],
                        'data': [
                            [
                                parser.parse('2017-12-27T15:53:26.000-05:00'),
                                parser.parse('2017-12-27T15:58:20.000-05:00'),
                                1,
                            ],
                            [
                                parser.parse('2017-12-27T15:58:20.000-05:00'),
                                parser.parse('2017-12-27T15:58:50.000-05:00'),
                                2,
                            ],
                        ],
                    },
                ),
                (
                    'group_tree',
                    {
                        'fields': [
                            'What_kind_of_tree_is_this',
                            '_index',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            [
                                'pine',
                                1,
                                'Bird nest survey with nested repeatable groups',
                                1,
                            ],
                            [
                                'spruce',
                                2,
                                'Bird nest survey with nested repeatable groups',
                                1,
                            ],
                            [
                                'nan',
                                3,
                                'Bird nest survey with nested repeatable groups',
                                2,
                            ],
                        ],
                    },
                ),
                (
                    'group_nest',
                    {
                        'fields': [
                            'How_high_above_the_ground_is_the_nest',
                            'How_many_eggs_are_in_the_nest',
                            '_index',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            [13, 3, 1, 'group_tree', 1],
                            [15, 1, 2, 'group_tree', 1],
                            [10, 2, 3, 'group_tree', 2],
                            [23, 1, 4, 'group_tree', 3],
                        ],
                    },
                ),
                (
                    'group_egg',
                    {
                        'fields': [
                            'Describe_the_egg',
                            '_parent_table_name',
                            '_parent_index',
                        ],
                        'data': [
                            ['brown and speckled; medium', 'group_nest', 1],
                            [
                                'brown and speckled; large; cracked',
                                'group_nest',
                                1,
                            ],
                            ['light tan; small', 'group_nest', 1],
                            ['cream-colored', 'group_nest', 2],
                            ['reddish-brown; medium', 'group_nest', 3],
                            ['reddish-brown; small', 'group_nest', 3],
                            ['grey and speckled', 'group_nest', 4],
                        ],
                    },
                ),
            ]
        )
        self.assertEqual(export_dict, expected_dict)

    def test_repeats_alias(self):
        title, schemas, submissions = build_fixture('grouped_repeatable_alias')
        fp = FormPack(schemas, title)
        options = {'versions': 'rgv1'}
        export = fp.export(**options).to_dict(submissions)

        self.assertEqual(
            export,
            OrderedDict(
                [
                    (
                        'Grouped Repeatable Alias',
                        {
                            'fields': [
                                'start',
                                'end',
                                'household_location',
                                '_index',
                            ],
                            'data': [
                                [
                                    '2016-03-14T14:15:48.000-04:00',
                                    '2016-03-14T14:18:35.000-04:00',
                                    'montreal',
                                    1,
                                ],
                                [
                                    '2016-03-14T14:14:10.000-04:00',
                                    '2016-03-14T14:15:48.000-04:00',
                                    'marseille',
                                    2,
                                ],
                                [
                                    '2016-03-14T14:13:53.000-04:00',
                                    '2016-03-14T14:14:10.000-04:00',
                                    'rocky mountains',
                                    3,
                                ],
                                [
                                    '2016-03-14T14:12:54.000-04:00',
                                    '2016-03-14T14:13:53.000-04:00',
                                    'toronto',
                                    4,
                                ],
                                [
                                    '2016-03-14T14:18:35.000-04:00',
                                    '2016-03-14T15:19:20.000-04:00',
                                    'new york',
                                    5,
                                ],
                                [
                                    '2016-03-14T14:11:25.000-04:00',
                                    '2016-03-14T14:12:03.000-04:00',
                                    'boston',
                                    6,
                                ],
                            ],
                        },
                    ),
                    (
                        'houshold_member_repeat',
                        {
                            'fields': [
                                'household_member_name',
                                '_parent_table_name',
                                '_parent_index',
                            ],
                            'data': [
                                ['peter', 'Grouped Repeatable Alias', 1],
                                ['kyle', 'Grouped Repeatable Alias', 2],
                                ['linda', 'Grouped Repeatable Alias', 2],
                                ['morty', 'Grouped Repeatable Alias', 3],
                                ['tony', 'Grouped Repeatable Alias', 4],
                                ['mary', 'Grouped Repeatable Alias', 4],
                                ['emma', 'Grouped Repeatable Alias', 5],
                                ['parker', 'Grouped Repeatable Alias', 5],
                                ['amadou', 'Grouped Repeatable Alias', 6],
                                ['esteban', 'Grouped Repeatable Alias', 6],
                                ['suzie', 'Grouped Repeatable Alias', 6],
                                ['fiona', 'Grouped Repeatable Alias', 6],
                                ['phillip', 'Grouped Repeatable Alias', 6],
                            ],
                        },
                    ),
                ]
            ),
        )

    def test_substitute_xml_names_for_missing_labels(self):
        title, schemas, submissions = build_fixture('grouped_translated')

        # Remove a choice's labels
        self.assertEqual(
            schemas[0]['content']['choices'][0]['label'],
            ['Spherical', 'Esférico'],
        )
        del schemas[0]['content']['choices'][0]['label']

        # Remove a group's labels
        self.assertEqual(
            schemas[0]['content']['survey'][2]['label'],
            ['External Characteristics', 'Características externas'],
        )
        del schemas[0]['content']['survey'][2]['label']

        # Remove a grouped question's labels
        self.assertEqual(
            schemas[0]['content']['survey'][4]['label'],
            [
                'How many segments does your body have?',
                '¿Cuántos segmentos tiene tu cuerpo?',
            ],
        )
        del schemas[0]['content']['survey'][4]['label']

        # Remove a non-grouped question's labels
        self.assertEqual(
            schemas[0]['content']['survey'][6]['label'],
            [
                'Do you have body fluids that occupy intracellular space?',
                '¿Tienes fluidos corporales que ocupan espacio intracelular?',
            ],
        )
        del schemas[0]['content']['survey'][6]['label']

        fp = FormPack(schemas, title)
        options = {
            'versions': 'grouped_translated_v1',
            'hierarchy_in_labels': True,
        }

        # Missing labels should be replaced with XML names
        english_export = fp.export(lang='English', **options).to_dict(
            submissions
        )
        self.assertEqual(
            english_export[title]['fields'],
            [
                'start',
                'end',
                'external_characteristics/What kind of symmetry do you have?',
                'external_characteristics/What kind of symmetry do you have?/spherical',
                'external_characteristics/What kind of symmetry do you have?/Radial',
                'external_characteristics/What kind of symmetry do you have?/Bilateral',
                'external_characteristics/How_many_segments_does_your_body_have',
                'Do_you_have_body_flu_intracellular_space',
                'Do you descend from an ancestral unicellular organism?',
            ],
        )
        self.assertEqual(
            english_export[title]['data'][0][2], 'spherical Radial Bilateral'
        )
        spanish_export = fp.export(lang='Español', **options).to_dict(
            submissions
        )
        self.assertEqual(
            spanish_export[title]['fields'],
            [
                'start',
                'end',
                'external_characteristics/¿Qué tipo de simetría tiene?',
                'external_characteristics/¿Qué tipo de simetría tiene?/spherical',
                'external_characteristics/¿Qué tipo de simetría tiene?/Radial',
                'external_characteristics/¿Qué tipo de simetría tiene?/Bilateral',
                'external_characteristics/How_many_segments_does_your_body_have',
                'Do_you_have_body_flu_intracellular_space',
                '¿Desciende de un organismo unicelular ancestral?',
            ],
        )
        self.assertEqual(
            spanish_export[title]['data'][0][2], 'spherical Radial Bilateral'
        )

    def test_substitute_xml_names_for_missing_translations(self):
        title, schemas, submissions = build_fixture('grouped_translated')

        # Remove a choice's translation
        self.assertEqual(
            schemas[0]['content']['choices'][0]['label'],
            ['Spherical', 'Esférico'],
        )
        schemas[0]['content']['choices'][0]['label'] = [
            'Spherical',
            UNTRANSLATED,
        ]

        # Remove a group's translation
        self.assertEqual(
            schemas[0]['content']['survey'][2]['label'],
            ['External Characteristics', 'Características externas'],
        )
        schemas[0]['content']['survey'][2]['label'] = [
            'External Characteristics',
            UNTRANSLATED,
        ]

        # Remove a grouped question's translation
        self.assertEqual(
            schemas[0]['content']['survey'][4]['label'],
            [
                'How many segments does your body have?',
                '¿Cuántos segmentos tiene tu cuerpo?',
            ],
        )
        schemas[0]['content']['survey'][4]['label'] = [
            'How many segments does your body have?',
            UNTRANSLATED,
        ]

        # Remove a non-grouped question's translation
        self.assertEqual(
            schemas[0]['content']['survey'][6]['label'],
            [
                'Do you have body fluids that occupy intracellular space?',
                '¿Tienes fluidos corporales que ocupan espacio intracelular?',
            ],
        )
        schemas[0]['content']['survey'][6]['label'] = [
            'Do you have body fluids that occupy intracellular space?',
            UNTRANSLATED,
        ]

        fp = FormPack(schemas, title)
        options = {
            'versions': 'grouped_translated_v1',
            'hierarchy_in_labels': True,
        }

        # All the English translations should still be present
        english_export = fp.export(lang='English', **options).to_dict(
            submissions
        )
        self.assertEqual(
            english_export[title]['fields'],
            [
                'start',
                'end',
                'External Characteristics/What kind of symmetry do you have?',
                'External Characteristics/What kind of symmetry do you have?/Spherical',
                'External Characteristics/What kind of symmetry do you have?/Radial',
                'External Characteristics/What kind of symmetry do you have?/Bilateral',
                'External Characteristics/How many segments does your body have?',
                'Do you have body fluids that occupy intracellular space?',
                'Do you descend from an ancestral unicellular organism?',
            ],
        )
        self.assertEqual(
            english_export[title]['data'][0][2], 'Spherical Radial Bilateral'
        )

        # Missing Spanish translations should be replaced with XML names
        spanish_export = fp.export(lang='Español', **options).to_dict(
            submissions
        )
        self.assertEqual(
            spanish_export[title]['fields'],
            [
                'start',
                'end',
                'external_characteristics/¿Qué tipo de simetría tiene?',
                'external_characteristics/¿Qué tipo de simetría tiene?/spherical',
                'external_characteristics/¿Qué tipo de simetría tiene?/Radial',
                'external_characteristics/¿Qué tipo de simetría tiene?/Bilateral',
                'external_characteristics/How_many_segments_does_your_body_have',
                'Do_you_have_body_flu_intracellular_space',
                '¿Desciende de un organismo unicelular ancestral?',
            ],
        )
        self.assertEqual(
            spanish_export[title]['data'][0][2], 'spherical Radial Bilateral'
        )

    def test_csv(self):
        title, schemas, submissions = build_fixture('grouped_questions')
        fp = FormPack(schemas, title)
        options = {'versions': 'gqs'}
        csv_data = '\n'.join(fp.export(**options).to_csv(submissions))

        expected = """
        "q1";"g1q1";"g1sg1q1";"g1q2";"g2q1";"qz"
        "respondent1's r1";"respondent1's r2";"respondent1's r2.5";"respondent1's r2.75 :)";"respondent1's r3";"respondent1's r4"
        "respondent2's r1";"respondent2's r2";"respondent2's r2.5";"respondent2's r2.75 :)";"respondent2's r3";"respondent2's r4"
        """

        self.assertTextEqual(csv_data, expected)

        options = {'versions': 'gqs', 'hierarchy_in_labels': True}
        csv_data = '\n'.join(fp.export(**options).to_csv(submissions))

        expected = """
        "q1";"g1/g1q1";"g1/sg1/g1sg1q1";"g1/g1q2";"g2/g2q1";"qz"
        "respondent1's r1";"respondent1's r2";"respondent1's r2.5";"respondent1's r2.75 :)";"respondent1's r3";"respondent1's r4"
        "respondent2's r1";"respondent2's r2";"respondent2's r2.5";"respondent2's r2.75 :)";"respondent2's r3";"respondent2's r4"
        """

        self.assertTextEqual(csv_data, expected)

        options = {
            'versions': 'gqs',
            'hierarchy_in_labels': True,
            'lang': UNTRANSLATED,
        }
        csv_data = '\n'.join(fp.export(**options).to_csv(submissions))

        expected = """
        "Q1";"Group 1/G1Q1";"Group 1/Sub Group 1/G1SG1Q1";"Group 1/G1Q2";"g2/G2Q1";"QZed"
        "respondent1's r1";"respondent1's r2";"respondent1's r2.5";"respondent1's r2.75 :)";"respondent1's r3";"respondent1's r4"
        "respondent2's r1";"respondent2's r2";"respondent2's r2.5";"respondent2's r2.75 :)";"respondent2's r3";"respondent2's r4"
        """
        self.assertTextEqual(csv_data, expected)

        title, schemas, submissions = restaurant_profile
        fp = FormPack(schemas, title)
        options = {'versions': 'rpV3', 'lang': fp[1].translations[1]}
        csv_data = '\n'.join(fp.export(**options).to_csv(submissions))

        expected = """
        "nom du restaurant";"lieu";"_lieu_latitude";"_lieu_longitude";"_lieu_altitude";"_lieu_precision";"type de restaurant"
        "Taco Truck";"13.42 -25.43";"13.42";"-25.43";"";"";"avec vente à emporter"
        "Harvest";"12.43 -24.53";"12.43";"-24.53";"";"";"traditionnel"
        """

        self.assertTextEqual(csv_data, expected)

    def test_csv_quote_escaping(self):
        title, schemas, submissions = build_fixture(
            'quotes_newlines_and_long_urls'
        )
        fp = FormPack(schemas, title)
        csv_lines = list(fp.export().to_csv(submissions))
        expected_lines = []
        expected_lines.append(
            '"Enter_some_long_text_and_linebreaks_here";'
            '"Some_other_question"'
        )
        expected_lines.append(
            '"Check out this URL I found:\nhttps://now.read.this/?Never%20forg'
            'et%20that%20you%20are%20one%20of%20a%20kind.%20Never%20forget%20t'
            'hat%20if%20there%20weren%27t%20any%20need%20for%20you%20in%20all%'
            '20your%20uniqueness%20to%20be%20on%20this%20earth%2C%20you%20woul'
            'dn%27t%20be%20here%20in%20the%20first%20place.%20And%20never%20fo'
            'rget%2C%20no%20matter%20how%20overwhelming%20life%27s%20challenge'
            's%20and%20problems%20seem%20to%20be%2C%20that%20one%20person%20ca'
            'n%20make%20a%20difference%20in%20the%20world.%20In%20fact%2C%20it'
            '%20is%20always%20because%20of%20one%20person%20that%20all%20the%2'
            '0changes%20that%20matter%20in%20the%20world%20come%20about.%20So%'
            '20be%20that%20one%20person' + ('!' * 3000) + '";"yes"'
        )
        expected_lines.append(
            '"Hi, my name is Roger.""\n\nI like to enter quotes randomly and '
            'follow them with new lines.";"yes"'
        )
        expected_lines.append('"This one has no linebreaks";"no"')
        expected_lines.append('"This\nis\nnot\na Haiku";"yes"')
        expected_lines.append(
            '"""Hands up!"" He yelled.\nWhy?""\n'
            '''She couldn't understand anything.";"yes"'''
        )

        self.assertListEqual(csv_lines, expected_lines)

    def test_csv_with_tag_headers(self):
        title, schemas, submissions = build_fixture('dietary_needs')
        fp = FormPack(schemas, title)
        options = {'versions': 'dietv1', 'tag_cols_for_header': ['hxl']}
        rows = list(fp.export(**options).to_csv(submissions))
        assert rows[1] == ('"#loc+name";"#indicator+diet";"";"";"";""')

    def test_csv_with_tag_headers_select_multiple_summary_or_details(self):
        """
        The tag header row needs to change in accordance with the
        `multiple_select` export option
        """
        title, schemas, submissions = build_fixture('dietary_needs')
        fp = FormPack(schemas, title)
        options = {'versions': 'dietv1', 'tag_cols_for_header': ['hxl']}

        rows = list(
            fp.export(multiple_select='summary', **options).to_csv(submissions)
        )
        assert rows[1] == ('"#loc+name";"#indicator+diet"')

        rows = list(
            fp.export(multiple_select='details', **options).to_csv(submissions)
        )
        assert rows[1] == ('"#loc+name";"#indicator+diet";"";"";""')

    # disabled for now
    # @raises(RuntimeError)
    # def test_csv_on_repeatable_groups(self):
    #     title, schemas, submissions = build_fixture('grouped_repeatable')
    #     fp = FormPack(schemas, title)
    #     options = {'versions': 'rgv1'}
    #     list(fp.export(**options).to_csv(submissions))

    def test_export_with_split_fields(self):
        title, schemas, submissions = restaurant_profile
        fp = FormPack(schemas, title)
        options = {'versions': 'rpV4'}
        export = fp.export(**options).to_dict(submissions)['Restaurant profile']
        expected = {
            'fields': [
                'restaurant_name',
                'location',
                '_location_latitude',
                '_location_longitude',
                '_location_altitude',
                '_location_precision',
                'eatery_type',
                'eatery_type/sit_down',
                'eatery_type/takeaway',
            ],
            'data': [
                [
                    'Taco Truck',
                    '13.42 -25.43',
                    '13.42',
                    '-25.43',
                    '',
                    '',
                    'takeaway sit_down',
                    '1',
                    '1',
                ],
                [
                    'Harvest',
                    '12.43 -24.53',
                    '12.43',
                    '-24.53',
                    '',
                    '',
                    'sit_down',
                    '1',
                    '0',
                ],
                [
                    'Wololo',
                    '12.43 -24.54 1 0',
                    '12.43',
                    '-24.54',
                    '1',
                    '0',
                    '',
                    '0',
                    '0',
                ],
                [
                    'Los pollos hermanos',
                    '12.43 -24.54 1',
                    '12.43',
                    '-24.54',
                    '1',
                    '',
                    '',
                    '',
                    '',
                ],
            ],
        }

        self.assertEqual(export, expected)

        options = {
            'versions': 'rpV4',
            'group_sep': '::',
            'hierarchy_in_labels': True,
            'lang': fp[-1].translations[1],
        }
        export = fp.export(**options).to_dict(submissions)['Restaurant profile']

        expected = {
            'fields': [
                'nom du restaurant',
                'lieu',
                '_lieu_latitude',
                '_lieu_longitude',
                '_lieu_altitude',
                '_lieu_precision',
                'type de restaurant',
                'type de restaurant::traditionnel',
                'type de restaurant::avec vente à emporter',
            ],
            'data': [
                [
                    'Taco Truck',
                    '13.42 -25.43',
                    '13.42',
                    '-25.43',
                    '',
                    '',
                    'avec vente à emporter traditionnel',
                    '1',
                    '1',
                ],
                [
                    'Harvest',
                    '12.43 -24.53',
                    '12.43',
                    '-24.53',
                    '',
                    '',
                    'traditionnel',
                    '1',
                    '0',
                ],
                [
                    'Wololo',
                    '12.43 -24.54 1 0',
                    '12.43',
                    '-24.54',
                    '1',
                    '0',
                    '',
                    '0',
                    '0',
                ],
                [
                    'Los pollos hermanos',
                    '12.43 -24.54 1',
                    '12.43',
                    '-24.54',
                    '1',
                    '',
                    '',
                    '',
                    '',
                ],
            ],
        }

        self.assertEqual(export, expected)

    def test_export_with_split_fields_gps_fields_and_multiple_selects_xls_types(
        self,
    ):
        title, schemas, submissions = restaurant_profile
        fp = FormPack(schemas, title)
        options = {'versions': 'rpV4', 'xls_types_as_text': False}
        export = fp.export(**options).to_dict(submissions)['Restaurant profile']
        expected = {
            'fields': [
                'restaurant_name',
                'location',
                '_location_latitude',
                '_location_longitude',
                '_location_altitude',
                '_location_precision',
                'eatery_type',
                'eatery_type/sit_down',
                'eatery_type/takeaway',
            ],
            'data': [
                [
                    'Taco Truck',
                    '13.42 -25.43',
                    13.42,
                    -25.43,
                    '',
                    '',
                    'takeaway sit_down',
                    1,
                    1,
                ],
                [
                    'Harvest',
                    '12.43 -24.53',
                    12.43,
                    -24.53,
                    '',
                    '',
                    'sit_down',
                    1,
                    0,
                ],
                ['Wololo', '12.43 -24.54 1 0', 12.43, -24.54, 1, 0, '', 0, 0],
                [
                    'Los pollos hermanos',
                    '12.43 -24.54 1',
                    12.43,
                    -24.54,
                    1,
                    '',
                    '',
                    '',
                    '',
                ],
            ],
        }

        self.assertEqual(export, expected)

    def test_xlsx(self):
        title, schemas, submissions = build_fixture('grouped_repeatable')
        fp = FormPack(schemas, title)
        options = {'versions': 'rgv1'}

        with TempDir() as d:
            xls = d / 'foo.xlsx'
            fp.export(**options).to_xlsx(xls, submissions)
            assert xls.is_file()

    def test_xlsx_with_types(self):
        title, schemas, submissions = build_fixture('nested_grouped_repeatable')
        fp = FormPack(schemas, title)
        options = {'versions': 'bird_nests_v2', 'xls_types_as_text': False}

        with TempDir() as d:
            xls = d / 'foo.xlsx'
            fp.export(**options).to_xlsx(xls, submissions)
            assert xls.is_file()

    def test_xlsx_long_sheet_names_and_invalid_chars(self):
        title, schemas, submissions = build_fixture('long_names')
        fp = FormPack(schemas, title)
        options = {
            'versions': 'long_survey_name__the_quick__brown_fox_jumps'
            '_over_the_lazy_dog_v1'
        }

        with TempDir() as d:
            xls = d / 'foo.xlsx'
            fp.export(**options).to_xlsx(xls, submissions)
            assert xls.is_file()
            book = openpyxl.load_workbook(xls)
            assert book.sheetnames == [
                'long survey name_ the quick,...',
                'long_group_name__Victor_jagt...',
                'long_group_name__Victor_... (1)',
            ]

    def test_xlsx_too_long_string(self):
        """
        Make sure a warning is prepended when a response exceeds the maximum
        number of characters allowed in an Excel cell. Also, verify that
        subsequent responses in the same row render properly (see #309).
        """
        MAX_CHARS_IN_CELL = 32767
        title, schemas, submissions = build_fixture(
            'quotes_newlines_and_long_urls'
        )
        fp = FormPack(schemas, title)
        too_long = 'x' * (MAX_CHARS_IN_CELL + 1)
        submissions[0]['Enter_some_long_text_and_linebreaks_here'] = too_long
        expected_first_row = [
            (
                '<WARNING: Truncated to Excel limit of 32767 characters!>'
                + too_long
            )[:MAX_CHARS_IN_CELL],
            'yes',
        ]
        with TempDir() as d:
            xls = d / 'foo.xlsx'
            fp.export().to_xlsx(xls, submissions)
            assert xls.is_file()
            book = openpyxl.load_workbook(xls)
            sheet = book[title]
            row_values = [cell.value for cell in sheet[2]]
            assert row_values == expected_first_row

    def test_xlsx_too_long_url(self):
        """
        A too-long URL should be written, intact, as a plain string.
        """
        title, schemas, submissions = build_fixture(
            'quotes_newlines_and_long_urls'
        )
        fp = FormPack(schemas, title)
        expected_first_row = [
            'Check out this URL I found:\nhttps://now.read.this/?Never%20forg'
            'et%20that%20you%20are%20one%20of%20a%20kind.%20Never%20forget%20t'
            'hat%20if%20there%20weren%27t%20any%20need%20for%20you%20in%20all%'
            '20your%20uniqueness%20to%20be%20on%20this%20earth%2C%20you%20woul'
            'dn%27t%20be%20here%20in%20the%20first%20place.%20And%20never%20fo'
            'rget%2C%20no%20matter%20how%20overwhelming%20life%27s%20challenge'
            's%20and%20problems%20seem%20to%20be%2C%20that%20one%20person%20ca'
            'n%20make%20a%20difference%20in%20the%20world.%20In%20fact%2C%20it'
            '%20is%20always%20because%20of%20one%20person%20that%20all%20the%2'
            '0changes%20that%20matter%20in%20the%20world%20come%20about.%20So%'
            '20be%20that%20one%20person' + ('!' * 3000),
            'yes'
        ]
        with TempDir() as d:
            xls = d / 'foo.xlsx'
            fp.export().to_xlsx(xls, submissions)
            assert xls.is_file()
            book = openpyxl.load_workbook(xls)
            sheet = book[title]
            row_values = [cell.value for cell in sheet[2]]
            assert row_values == expected_first_row

    @pytest.mark.slow
    def test_xlsx_too_many_urls(self):
        """
        Excel doesn't allow more than 65,530 URLs per worksheet. URLs beyond
        this limit should be written as plain strings.
        """
        GOODNESS_LOOK_AT_THOSE_URLS = 65530
        title, schemas, submissions = build_fixture(
            'quotes_newlines_and_long_urls'
        )
        version = submissions[0]['__version__']
        # There's already a URL in the fixture data, but add 1 here just to
        # make it obvious that the limit is being exceeded
        for i in range(GOODNESS_LOOK_AT_THOSE_URLS + 1):
            submissions.append(
                {
                    'Enter_some_long_text_and_linebreaks_here': f'http://{i}',
                    'Some_other_question': 'yes',
                    '__version__': version,
                }
            )
        expected_last_row = [f'http://{i}', 'yes']
        fp = FormPack(schemas, title)
        # Faster than writing to a file, but still takes about 5 seconds
        temporary_xlsx = io.BytesIO()
        with warnings.catch_warnings():
            warnings.filterwarnings(
                'error',
                message='Ignoring URL',
                category=UserWarning,
                module='xlsxwriter',
            )
            fp.export().to_xlsx(temporary_xlsx, submissions)
        book = openpyxl.load_workbook(temporary_xlsx, read_only=True)
        sheet = book[title]
        row_values = [cell.value for cell in sheet[len(submissions) + 1]]
        assert row_values == expected_last_row

    def test_xlsx_with_tag_headers(self):
        title, schemas, submissions = build_fixture('hxl_grouped_repeatable')
        fp = FormPack(schemas, title)
        options = {'versions': 'hxl_rgv1', 'tag_cols_for_header': ['hxl']}
        with TempDir() as d:
            xls = d / 'foo.xlsx'
            fp.export(**options).to_xlsx(xls, submissions)
            assert xls.is_file()
            book = openpyxl.load_workbook(xls, data_only=True)
            # Verify main sheet
            sheet = book['Household survey with HXL an...']
            row_values = [cell.value for cell in sheet[2]]
            assert row_values == ['#date+start', '#date+end', '#loc+name', None]
            # Verify repeating group
            sheet = book['houshold_member_repeat']
            row_values = [cell.value for cell in sheet[2]]
            assert row_values == ['#beneficiary', None, None]

    def test_force_index(self):
        title, schemas, submissions = customer_satisfaction

        forms = FormPack(schemas, title)
        export = forms.export(force_index=True).to_dict(submissions)
        expected = OrderedDict(
            {
                'Customer Satisfaction': {
                    'fields': [
                        'restaurant_name',
                        'customer_enjoyment',
                        '_index',
                    ],
                    'data': [
                        ['Felipes', 'yes', 1],
                        ['Dunkin Donuts', 'no', 2],
                        ['McDonalds', 'no', 3],
                    ],
                }
            }
        )

        self.assertEqual(export, expected)

    def test_copy_fields(self):
        title, schemas, submissions = customer_satisfaction

        forms = FormPack(schemas, title)
        export = forms.export(
            copy_fields=('_uuid', '_submission_time', ValidationStatusCopyField)
        )
        exported = export.to_dict(submissions)
        expected = OrderedDict(
            {
                'Customer Satisfaction': {
                    'fields': [
                        'restaurant_name',
                        'customer_enjoyment',
                        '_uuid',
                        '_submission_time',
                        '_validation_status',
                    ],
                    'data': [
                        [
                            'Felipes',
                            'yes',
                            '90dd7750f83011e590707c7a9125d07d',
                            '2016-04-01 19:57:45.306805',
                            'validation_status_approved',
                        ],
                        [
                            'Dunkin Donuts',
                            'no',
                            '90dd7750f83011e590707c7a9125d08d',
                            '2016-04-02 19:57:45.306805',
                            'validation_status_approved',
                        ],
                        [
                            'McDonalds',
                            'no',
                            '90dd7750f83011e590707c7a9125d09d',
                            '2016-04-03 19:57:45.306805',
                            'validation_status_approved',
                        ],
                    ],
                }
            }
        )

        self.assertDictEquals(exported, expected)

    def test_copy_fields_and_force_index_and_unicode(self):
        title, schemas, submissions = customer_satisfaction

        fp = FormPack(schemas, 'رضا العملاء')
        export = fp.export(
            copy_fields=(
                '_uuid',
                '_submission_time',
                ValidationStatusCopyField,
            ),
            force_index=True,
        )
        exported = export.to_dict(submissions)
        expected = OrderedDict(
            {
                'رضا العملاء': {
                    'fields': [
                        'restaurant_name',
                        'customer_enjoyment',
                        '_uuid',
                        '_submission_time',
                        '_validation_status',
                        '_index',
                    ],
                    'data': [
                        [
                            'Felipes',
                            'yes',
                            '90dd7750f83011e590707c7a9125d07d',
                            '2016-04-01 19:57:45.306805',
                            'validation_status_approved',
                            1,
                        ],
                        [
                            'Dunkin Donuts',
                            'no',
                            '90dd7750f83011e590707c7a9125d08d',
                            '2016-04-02 19:57:45.306805',
                            'validation_status_approved',
                            2,
                        ],
                        [
                            'McDonalds',
                            'no',
                            '90dd7750f83011e590707c7a9125d09d',
                            '2016-04-03 19:57:45.306805',
                            'validation_status_approved',
                            3,
                        ],
                    ],
                }
            }
        )

        self.assertEqual(exported, expected)

        with TempDir() as d:
            xls = d / 'test.xlsx'
            fp.export().to_xlsx(xls, submissions)
            assert xls.is_file()

    def test_copy_fields_multiple_versions(self):
        title, schemas, submissions = restaurant_profile

        forms = FormPack(schemas, title)
        export = forms.export(versions=forms.versions, copy_fields=('_uuid',))
        exported = export.to_dict(submissions)
        expected = OrderedDict(
            {
                'Restaurant profile': {
                    'fields': [
                        'restaurant_name',
                        'location',
                        '_location_latitude',
                        '_location_longitude',
                        '_location_altitude',
                        '_location_precision',
                        'eatery_type',
                        'eatery_type/sit_down',
                        'eatery_type/takeaway',
                        '_uuid',
                    ],
                    'data': [
                        [
                            'Felipes',
                            '12.34 -23.45',
                            '12.34',
                            '-23.45',
                            '',
                            '',
                            '',
                            '',
                            '',
                            '5dd6ecda-b993-42fc-95c2-7856a8940acf',
                        ],
                        [
                            'Felipes',
                            '12.34 -23.45',
                            '12.34',
                            '-23.45',
                            '',
                            '',
                            '',
                            '',
                            '',
                            'd6dee2e1-e0e6-4d08-9ad4-d78d77079f85',
                        ],
                        [
                            'Taco Truck',
                            '13.42 -25.43',
                            '13.42',
                            '-25.43',
                            '',
                            '',
                            'takeaway',
                            '',
                            '',
                            '3f2ac742-305a-4b0d-b7ef-f7f57fcd14dc',
                        ],
                        [
                            'Harvest',
                            '12.43 -24.53',
                            '12.43',
                            '-24.53',
                            '',
                            '',
                            'sit_down',
                            '',
                            '',
                            '3195b926-1578-4bac-80fc-735129a34090',
                        ],
                        [
                            'Taco Truck',
                            '13.42 -25.43',
                            '13.42',
                            '-25.43',
                            '',
                            '',
                            'takeaway sit_down',
                            '1',
                            '1',
                            '04cbcf32-ecbd-4801-829b-299463dcd125',
                        ],
                        [
                            'Harvest',
                            '12.43 -24.53',
                            '12.43',
                            '-24.53',
                            '',
                            '',
                            'sit_down',
                            '1',
                            '0',
                            '1f21b881-db1d-4629-9b82-f4111630187d',
                        ],
                        [
                            'Wololo',
                            '12.43 -24.54 1 0',
                            '12.43',
                            '-24.54',
                            '1',
                            '0',
                            '',
                            '0',
                            '0',
                            'fda7e49b-6c84-4cfe-b1a8-3de997ac0880',
                        ],
                        [
                            'Los pollos hermanos',
                            '12.43 -24.54 1',
                            '12.43',
                            '-24.54',
                            '1',
                            '',
                            '',
                            '',
                            '',
                            'a4277940-c8f3-4564-ad3b-14e28532a976',
                        ],
                    ],
                }
            }
        )

        self.assertDictEquals(exported, expected)

    def test_choices_external_as_text_field(self):
        title, schemas, submissions = build_fixture(
            'sanitation_report_external'
        )

        fp = FormPack(schemas, title)
        export = fp.export(lang=UNTRANSLATED)
        exported = export.to_dict(submissions)
        expected = OrderedDict(
            [
                (
                    'Sanitation report external',
                    {
                        'fields': [
                            'Restaurant name',
                            'How did this restaurant do on its sanitation report?',
                            'Report date',
                        ],
                        'data': [
                            ['Felipes', 'A', '012345'],
                            ['Chipotle', 'C', '012346'],
                            ['Dunkin Donuts', 'D', '012347'],
                            ['Boloco', 'B', '012348'],
                        ],
                    },
                )
            ]
        )

        self.assertEqual(exported, expected)

    def test_headers_of_multi_version_exports(self):
        title, schemas, submissions = build_fixture('site_inspection')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys()).to_dict(submissions)
        headers = export['Site inspection']['fields']
        self.assertListEqual(
            headers,
            [
                'inspector',
                'did_you_find_the_site',
                'was_there_damage_to_the_site',
                'ping',
                'rssi',
                'is_the_gate_secure',
                'is_plant_life_encroaching',
                'please_rate_the_impact_of_any_defects_observed',
                'was_there_damage_to_the_site_dupe',
            ],
        )

    def test_literacy_test_export(self):
        title, schemas, submissions = build_fixture('literacy_test')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys()).to_dict(submissions)
        headers = export['Literacy test']['fields']
        expected_headers = (
            [
                'russian_passage_1/Word at flash',
                'russian_passage_1/Duration of exercise',
                'russian_passage_1/Total words attempted',
                'russian_passage_1',
            ]
            + ['russian_passage_1/' + str(i) for i in range(1, 47)]
            + [
                'russian_passage_2/Word at flash',
                'russian_passage_2/Duration of exercise',
                'russian_passage_2/Total words attempted',
                'russian_passage_2',
            ]
            + ['russian_passage_2/' + str(i) for i in range(1, 47)]
        )
        self.assertListEqual(headers, expected_headers)
        # avoid heinous python-black reformatting where
        # EVERY 👏 SINGLE 👏 ITEM 👏 gets put on a separate line.
        # fmt: off
        expected_data = [
            [
                # Word at flash, duration of exercise, total words attempted
                '22', '16', '46',
                # Incorrect words as list in single column
                '1 2 4 8 10 19 20 21 29 30 33 39 46',
                # Incorrect words as binary values in separate columns
                '1', '1', '0', '1', '0', '0', '0', '1', '0', '1', '0', '0',
                '0', '0', '0', '0', '0', '0', '1', '1', '1', '0', '0', '0',
                '0', '0', '0', '0', '1', '1', '0', '0', '1', '0', '0', '0',
                '0', '0', '1', '0', '0', '0', '0', '0', '0', '1',
                # All the same for the  second literacy test question
                '21', '9', '46',
                '1 5 14 16 30 32 39',
                '1', '0', '0', '0', '1', '0', '0', '0', '0', '0', '0', '0',
                '0', '1', '0', '1', '0', '0', '0', '0', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '1', '0', '1', '0', '0', '0', '0',
                '0', '0', '1', '0', '0', '0', '0', '0', '0', '0',
            ], [
                '46', '14', '46',
                '1 2 3 4 5 6 7 8 9',
                '1', '1', '1', '1', '1', '1', '1', '1', '1', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
                '45', '7', '46',
                '1 11 29 46',
                '1', '0', '0', '0', '0', '0', '0', '0', '0', '0', '1', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
                '0', '0', '0', '0', '1', '0', '0', '0', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '1',
            ], [
                '9', '12', '46',
                '1 2 3 4 6 7 8',
                '1', '1', '1', '1', '0', '1', '1', '1', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
                '33', '7', '36',
                '1 11 20 30 32',
                '1', '0', '0', '0', '0', '0', '0', '0', '0', '0', '1', '0',
                '0', '0', '0', '0', '0', '0', '0', '1', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '1', '0', '1', '0', '0', '0', '0',
                '0', '0', '0', '0', '0', '0', '0', '0', '0', '0',
            ],
        ]
        # fmt: on
        self.assertListEqual(export['Literacy test']['data'], expected_data)

    def test_headers_of_multi_version_exports_with_copy_fields(self):
        title, schemas, submissions = build_fixture(
            'site_inspection', 'DATA_WITH_COPY_FIELDS'
        )

        fp = FormPack(schemas, title)
        export = fp.export(
            versions=fp.versions.keys(),
            copy_fields=(
                '_id',
                '_uuid',
                '_submission_time',
                ValidationStatusCopyField,
            ),
        ).to_dict(submissions)
        headers = export['Site inspection']['fields'][-4:]
        self.assertListEqual(
            headers, ['_id', '_uuid', '_submission_time', '_validation_status']
        )

    def test_spss_labels(self):
        fixture_name = 'long_unicode_labels'
        title, schemas, submissions = build_fixture(fixture_name)
        fp = FormPack(schemas, title)
        options = {
            'versions': 'long_unicode_labels_v1',
        }
        expected_label_file_names = [
            'long unicode labels to test SPSS export - English - SPSS labels.sps',
            'long unicode labels to test SPSS export - Français - SPSS labels.sps',
            'long unicode labels to test SPSS export - Swahili - SPSS labels.sps',
        ]
        # Export to an in-memory ZIP file
        raw_zip = BytesIO()
        fp.export(**options).to_spss_labels(raw_zip)
        raw_zip.seek(0)
        zipped = ZipFile(raw_zip, 'r')
        for name in expected_label_file_names:
            with open_fixture_file(fixture_name, name, 'r') as expected:
                actual = TextIOWrapper(
                    zipped.open(name, 'r'), newline=None, encoding='utf-8'
                )
                actual_content = actual.read()
                expected_content = expected.read()

                # ToDo remove condition when Python2 support is dropped
                if isinstance(actual_content, bytes):
                    actual_content = actual_content.decode('utf-8')

                assert actual_content == expected_content
        zipped.close()
        raw_zip.close()

    def test_untranslated_spss_labels(self):
        fixture_name = 'long_unicode_labels'
        title, schemas, submissions = build_fixture(fixture_name)
        # Remove every language except the first
        content = schemas[0]['content']
        first_translation = content['translations'][0]
        for sheet in 'survey', 'choices':
            for row in content[sheet]:
                for col in content['translated']:
                    try:
                        # Replace list of translations with first translation
                        row[col] = row[col][0]
                    except KeyError:
                        pass
        content['translated'] = []
        content['translations'] = [None]
        # Proceed with the export
        fp = FormPack(schemas, title)
        options = {
            'versions': 'long_unicode_labels_v1',
        }
        fixture_label_file_name = (
            'long unicode labels to test SPSS export - {} - '
            'SPSS labels.sps'.format(first_translation)
        )
        expected_label_file_name = (
            'long unicode labels to test SPSS export - ' 'SPSS labels.sps'
        )
        # Export to an in-memory ZIP file
        raw_zip = BytesIO()
        fp.export(**options).to_spss_labels(raw_zip)
        raw_zip.seek(0)
        zipped = ZipFile(raw_zip, 'r')
        with open_fixture_file(
            fixture_name, fixture_label_file_name, 'r'
        ) as expected:
            actual = TextIOWrapper(
                zipped.open(expected_label_file_name, 'r'),
                newline=None,
                encoding='utf-8',
            )
            actual_content = actual.read()
            expected_content = expected.read()
            # ToDo remove condition when Python2 support is dropped
            if isinstance(actual_content, bytes):
                actual_content = actual_content.decode('utf-8')

            assert actual_content == expected_content
        zipped.close()
        raw_zip.close()

    def test_select_multiple_summary(self):
        title, schemas, submissions = build_fixture('dietary_needs')
        fp = FormPack(schemas, title)
        export = fp.export(
            multiple_select='summary', versions=fp.versions.keys()
        ).to_dict(submissions)
        expected = OrderedDict(
            [
                (
                    'Dietary needs',
                    {
                        'fields': ['restaurant_name', 'dietary_accommodations'],
                        'data': [
                            ["Melba's", 'gluten_free'],
                            ['Land of Kush', 'vegan vegetarian'],
                            [
                                'Sweet 27',
                                'gluten_free vegan vegetarian lactose_free',
                            ],
                        ],
                    },
                )
            ]
        )
        assert export == expected

    def test_select_multiple_details(self):
        title, schemas, submissions = build_fixture('dietary_needs')
        fp = FormPack(schemas, title)
        export = fp.export(
            multiple_select='details', versions=fp.versions.keys()
        ).to_dict(submissions)
        expected = OrderedDict(
            [
                (
                    'Dietary needs',
                    {
                        'fields': [
                            'restaurant_name',
                            'dietary_accommodations/gluten_free',
                            'dietary_accommodations/vegan',
                            'dietary_accommodations/vegetarian',
                            'dietary_accommodations/lactose_free',
                        ],
                        'data': [
                            ["Melba's", '1', '0', '0', '0'],
                            ['Land of Kush', '0', '1', '1', '0'],
                            ['Sweet 27', '1', '1', '1', '1'],
                        ],
                    },
                )
            ]
        )
        assert export == expected

    def test_select_multiple_both(self):
        title, schemas, submissions = build_fixture('dietary_needs')
        fp = FormPack(schemas, title)
        export = fp.export(
            multiple_select='both', versions=fp.versions.keys()
        ).to_dict(submissions)
        expected = OrderedDict(
            [
                (
                    'Dietary needs',
                    {
                        'fields': [
                            'restaurant_name',
                            'dietary_accommodations',
                            'dietary_accommodations/gluten_free',
                            'dietary_accommodations/vegan',
                            'dietary_accommodations/vegetarian',
                            'dietary_accommodations/lactose_free',
                        ],
                        'data': [
                            ["Melba's", 'gluten_free', '1', '0', '0', '0'],
                            [
                                'Land of Kush',
                                'vegan vegetarian',
                                '0',
                                '1',
                                '1',
                                '0',
                            ],
                            [
                                'Sweet 27',
                                'gluten_free vegan vegetarian lactose_free',
                                '1',
                                '1',
                                '1',
                                '1',
                            ],
                        ],
                    },
                )
            ]
        )
        assert export == expected

    def test_select_multiple_with_different_options_in_multiple_versions(self):
        title, schemas, submissions = build_fixture('favorite_coffee')
        fp = FormPack(schemas, title)
        self.assertEqual(len(fp.versions), 2)

        export = fp.export(versions=fp.versions.keys()).to_dict(submissions)

        headers = export['Favorite coffee']['fields']
        self.assertListEqual(
            headers,
            [
                'favorite_coffee_type',
                'favorite_coffee_type/french',
                'favorite_coffee_type/italian',
                'favorite_coffee_type/american',
                'favorite_coffee_type/british',
                'brand_of_coffee_machine',
            ],
        )

        # Check length of each row
        for row in export['Favorite coffee']['data']:
            self.assertEqual(len(headers), len(row))

        # Ensure latest submissions is not shifted
        self.assertListEqual(
            export['Favorite coffee']['data'][-1],
            ['american british', '0', '0', '1', '1', 'Keurig'],
        )

    def test_select_multiple_with_unknown_options(self):
        title, schemas, submissions = build_fixture('favorite_coffee')
        fp = FormPack(schemas, title)
        self.assertEqual(len(fp.versions), 2)
        busted_submission = {
            '__version__': 'fcv2',
            'brand_of_coffee_machine': 'Keurig',
            'favorite_coffee_type': 'american narnian'
        }
        submissions = [busted_submission, *submissions]
        export = fp.export(multiple_select='both', versions=fp.versions.keys()).to_dict(submissions)
        for submission in export['Favorite coffee']['data']:
            self.assertEqual(len(submission), 6)
        first_submission = export['Favorite coffee']['data'][0]
        self.assertListEqual(
            first_submission,
            ['american narnian','0','0','1','0', 'Keurig']
        )



    def test_geojson_with_select_xml_label(self):
        title, schemas, submissions = build_fixture('geojson_and_selects')
        fp = FormPack(schemas, title)

        options = {'versions': 'v1', 'lang': '_xml', 'include_media_url': True}
        export = fp.export(**options)
        geojson_gen = export.to_geojson(
            submissions, geo_question_name='geo_location'
        )
        geojson_str = ''.join(geojson_gen)
        geojson_obj = json.loads(geojson_str)

        assert geojson_obj == {
            'type': 'FeatureCollection',
            'name': 'Geo and selects',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [
                            -76.60869,
                            39.306938,
                            11.0,
                        ],
                    },
                    'properties': {
                        'an_image': 'location.jpeg',
                        'an_image_URL': 'https://kc.kobo.org/media/original?media_file=/path/to/location.jpeg',
                        'current_location': 'inside',
                    },
                },
            ],
        }

    def test_geojson_with_select_label(self):
        title, schemas, submissions = build_fixture('geojson_and_selects')
        fp = FormPack(schemas, title)

        options = {
            'versions': 'v1',
            'lang': UNTRANSLATED,
            'include_media_url': True,
        }
        export = fp.export(**options)
        geojson_gen = export.to_geojson(
            submissions, geo_question_name='geo_location'
        )
        geojson_str = ''.join(geojson_gen)
        geojson_obj = json.loads(geojson_str)

        assert geojson_obj == {
            'type': 'FeatureCollection',
            'name': 'Geo and selects',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [
                            -76.60869,
                            39.306938,
                            11.0,
                        ],
                    },
                    'properties': {
                        'Take a photo of the location': 'location.jpeg',
                        'Take a photo of the location_URL': 'https://kc.kobo.org/media/original?media_file=/path/to/location.jpeg',
                        'Where are you?': 'Inside',
                    },
                },
            ],
        }

    def test_geojson_point(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        assert len(fp.versions) == 2

        export = fp.export(versions=fp.versions.keys())
        geojson_gen = export.to_geojson(submissions, geo_question_name='Point')
        geojson_str = ''.join(geojson_gen)
        geojson_obj = json.loads(geojson_str)

        assert geojson_obj == {
            'type': 'FeatureCollection',
            'name': 'I have points, traces, and shapes!',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [
                            -76.60869,
                            39.306938,
                            11.0,
                        ],
                    },
                    'properties': {
                        'start': '2019-07-19T18:42:37.313-04:00',
                        'end': '2019-07-19T18:47:10.516-04:00',
                        'Just_a_regular_text_question': 'Greenmount',
                    },
                },
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [
                            -58.442238,
                            -34.631098,
                            0.0,
                        ],
                    },
                    'properties': {
                        'start': '2019-07-19T18:49:05.982-04:00',
                        'end': '2019-07-19T19:03:07.602-04:00',
                        'Just_a_regular_text_question': 'Chacabuco',
                    },
                },
            ],
        }

    def test_geojson_trace(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        assert len(fp.versions) == 2

        export = fp.export(versions=fp.versions.keys())
        geojson_gen = export.to_geojson(submissions, geo_question_name='Trace')
        geojson_str = ''.join(geojson_gen)
        geojson_obj = json.loads(geojson_str)

        assert geojson_obj == {
            'type': 'FeatureCollection',
            'name': 'I have points, traces, and shapes!',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'LineString',
                        'coordinates': [
                            [-76.608323, 39.306032, 1.0],
                            [-76.608953, 39.308701, 2.0],
                            [-76.60938, 39.311313, 3.0],
                            [-76.604223, 39.3116, 4.0],
                            [-76.603804, 39.306077, 5.0],
                        ],
                    },
                    'properties': {
                        'start': '2019-07-19T18:42:37.313-04:00',
                        'end': '2019-07-19T18:47:10.516-04:00',
                        'Just_a_regular_text_question': 'Greenmount',
                    },
                },
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'LineString',
                        'coordinates': [
                            [-58.44218, -34.631089, 0.0],
                            [-58.439112, -34.635079, 0.0],
                            [-58.445635, -34.636562, 0.0],
                            [-58.44713, -34.634929, 0.0],
                        ],
                    },
                    'properties': {
                        'start': '2019-07-19T18:49:05.982-04:00',
                        'end': '2019-07-19T19:03:07.602-04:00',
                        'Just_a_regular_text_question': 'Chacabuco',
                    },
                },
            ],
        }

    def test_geojson_shape(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        assert len(fp.versions) == 2

        export = fp.export(versions=fp.versions.keys())
        geojson_gen = export.to_geojson(submissions, geo_question_name='Shape')
        geojson_str = ''.join(geojson_gen)
        geojson_obj = json.loads(geojson_str)

        assert geojson_obj == {
            'type': 'FeatureCollection',
            'name': 'I have points, traces, and shapes!',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Polygon',
                        'coordinates': [
                            [
                                [-76.608294, 39.305938, 0],
                                [-76.603656, 39.306138, 0],
                                [-76.604171, 39.31155, 0],
                                [-76.609332, 39.311288, 0],
                                [-76.609211, 39.309365, 0],
                                [-76.608294, 39.305938, 0],
                            ]
                        ],
                    },
                    'properties': {
                        'start': '2019-07-19T18:42:37.313-04:00',
                        'end': '2019-07-19T18:47:10.516-04:00',
                        'Just_a_regular_text_question': 'Greenmount',
                    },
                },
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Polygon',
                        'coordinates': [
                            [
                                [-58.447229, -34.6347, 0],
                                [-58.445613, -34.636607, 0],
                                [-58.438946, -34.635194, 0],
                                [-58.442056, -34.631063, 0],
                                [-58.447229, -34.6347, 0],
                            ]
                        ],
                    },
                    'properties': {
                        'start': '2019-07-19T18:49:05.982-04:00',
                        'end': '2019-07-19T19:03:07.602-04:00',
                        'Just_a_regular_text_question': 'Chacabuco',
                    },
                },
            ],
        }

    def test_kml_export_contains_all_geo_types(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        self.assertEqual(len(fp.versions), 2)

        export = fp.export(versions=fp.versions.keys())
        kml_str = ''.join(export.to_kml(submissions, flatten=True))
        root = ET.fromstring(kml_str)

        namespace = {'kml': 'http://earth.google.com/kml/2.2'}
        placemarks = root.findall('.//kml:Placemark', namespace)
        self.assertGreaterEqual(len(placemarks), 3)

        geometry_tags = {
            'Point': any(
                placemark.find('kml:Point', namespace) is not None
                for placemark in placemarks
            ),
            'LineString': any(
                placemark.find('kml:LineString', namespace) is not None
                for placemark in placemarks
            ),
            'Polygon': any(
                placemark.find('kml:Polygon', namespace) is not None
                for placemark in placemarks
            ),
        }
        self.assertDictEqual(
            geometry_tags,
            {
                'Point': True,
                'LineString': True,
                'Polygon': True,
            },
        )

    def test_kml_export_always_flattens(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys())

        # Call with flatten=False
        kml_str = ''.join(export.to_kml(submissions, flatten=False))
        root = ET.fromstring(kml_str)

        namespace = {'kml': 'http://earth.google.com/kml/2.2'}
        placemarks = root.findall('.//kml:Placemark', namespace)

        # If flattening failed, you'd see nested FeatureCollections or missing geometry.
        self.assertGreaterEqual(len(placemarks), 3)

    def test_kml_export_accepts_submission_iterator(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys())

        submission_iterator = iter(submissions)
        kml_str = ''.join(export.to_kml(submission_iterator, flatten=True))
        root = ET.fromstring(kml_str)

        namespace = {'kml': 'http://earth.google.com/kml/2.2'}
        placemarks = root.findall('.//kml:Placemark', namespace)

        self.assertGreaterEqual(len(placemarks), 3)

    def test_kml_export_schema_data_types_map_correctly(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys())

        kml_str = ''.join(export.to_kml(submissions, flatten=True))
        root = ET.fromstring(kml_str)

        namespace = {'kml': 'http://earth.google.com/kml/2.2'}
        placemarks = root.findall('.//kml:Placemark', namespace)

        # Map schema field names to expected KML geometry tags
        expected = {
            'geopoint': 'Point',
            'geotrace': 'LineString',
            'geoshape': 'Polygon',
        }

        for field_name, geometry_tag in expected.items():
            found = any(
                placemark.find(f'kml:{geometry_tag}', namespace) is not None
                for placemark in placemarks
            )
            self.assertTrue(
                found, f"{field_name} should produce {geometry_tag}"
            )

    def test_kml_export_maps_geojson_properties_to_extended_data(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys())

        kml_str = ''.join(export.to_kml(submissions[:1], flatten=True))
        root = ET.fromstring(kml_str)

        namespace = {'kml': 'http://earth.google.com/kml/2.2'}

        extended_data_elements = root.findall('.//kml:ExtendedData', namespace)

        # Should have at least one ExtendedData element per placemark
        _ = root.findall('.//kml:Placemark', namespace)
        self.assertGreater(
            len(extended_data_elements),
            0,
            'KML should contain ExtendedData elements for properties',
        )

        # Each ExtendedData should contain Data elements with name and value
        for extended_data in extended_data_elements:
            data_elements = extended_data.findall('kml:Data', namespace)
            self.assertGreater(
                len(data_elements),
                0,
                'ExtendedData should contain Data elements',
            )

            # Each Data element should have name attribute and value child
            for data_elem in data_elements:
                self.assertIsNotNone(
                    data_elem.get('name'),
                    'Data element should have name attribute',
                )
                value_elem = data_elem.find('kml:value', namespace)
                self.assertIsNotNone(
                    value_elem, 'Data element should contain value element'
                )

        # Verify specific expected properties appear in ExtendedData
        # (based on all_geo_types fixture fields)
        expected_properties = {
            'start',
            'end',
            'Just_a_regular_text_question',
            'Multiple_choice_question',
            'Multiple_select_question',
        }
        found_properties = set()
        for extended_data in extended_data_elements:
            for data_elem in extended_data.findall('kml:Data', namespace):
                prop_name = data_elem.get('name')
                if prop_name in expected_properties:
                    found_properties.add(prop_name)

        self.assertGreater(
            len(found_properties),
            0,
            'ExtendedData should contain expected properties from fixture',
        )

    def test_kml_extended_data_preserves_all_geojson_properties(self):
        export = Export.__new__(Export)
        kml_str = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<kml xmlns="http://earth.google.com/kml/2.2">\n'
            '  <Document>\n'
            '    <Placemark>\n'
            '      <name>None</name>\n'
            '      <description>placeholder</description>\n'
            '      <Point><coordinates>1,2,0</coordinates></Point>\n'
            '    </Placemark>\n'
            '  </Document>\n'
            '</kml>'
        )
        geojson_data = {
            'type': 'FeatureCollection',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {'type': 'Point', 'coordinates': [1, 2, 0]},
                    'properties': OrderedDict(
                        [
                            ('start', '2026-07-01T13:08:06.524-04:00'),
                            ('_uuid', '716ddcf9-e83a-41ce-855a-120c712df3e0'),
                            ('__version__', 'abc123'),
                            (
                                'meta/rootUuid',
                                'uuid:716ddcf9-e83a-41ce-855a-120c712df3e0',
                            ),
                            ('nullable', None),
                        ]
                    ),
                }
            ],
        }

        updated_kml = export._add_extended_data_to_kml(
            kml_str,
            geojson_data,
            ['716ddcf9-e83a-41ce-855a-120c712df3e0'],
        )
        root = ET.fromstring(updated_kml)
        namespace = {'kml': 'http://earth.google.com/kml/2.2'}

        data_names = [
            data_elem.get('name')
            for data_elem in root.findall(
                './/kml:ExtendedData/kml:Data', namespace
            )
        ]
        self.assertEqual(
            data_names,
            ['start', '_uuid', '__version__', 'meta/rootUuid', 'nullable'],
        )

        nullable_value = root.find(
            ".//kml:ExtendedData/kml:Data[@name='nullable']/kml:value",
            namespace,
        )
        self.assertIsNotNone(nullable_value)
        self.assertIsNone(nullable_value.text)

    def test_kml_extended_data_raises_on_count_mismatch(self):
        export = Export.__new__(Export)
        kml_str = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<kml xmlns="http://earth.google.com/kml/2.2">\n'
            '  <Document>\n'
            '    <Placemark><description>one</description></Placemark>\n'
            '    <Placemark><description>two</description></Placemark>\n'
            '  </Document>\n'
            '</kml>'
        )
        geojson_data = {
            'type': 'FeatureCollection',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {'type': 'Point', 'coordinates': [1, 2, 0]},
                    'properties': OrderedDict([('start', '2026-07-01')]),
                }
            ],
        }

        with self.assertRaises(RuntimeError):
            export._add_extended_data_to_kml(
                kml_str,
                geojson_data,
                ['716ddcf9-e83a-41ce-855a-120c712df3e0'],
            )

    def test_kml_extended_data_returns_original_on_parse_error(self):
        export = Export.__new__(Export)
        broken_kml = '<kml><Placemark>'

        result = export._add_extended_data_to_kml(
            broken_kml,
            {'type': 'FeatureCollection', 'features': []},
            [],
        )

        self.assertEqual(result, broken_kml)

    def test_collect_survey_instances_falls_back_to_meta_root_uuid(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys())

        submission = dict(submissions[0])
        submission.pop('_uuid', None)
        submission['meta/rootUuid'] = (
            'uuid:716ddcf9-e83a-41ce-855a-120c712df3e0'
        )

        survey_instances = export._collect_survey_instances([submission])

        self.assertEqual(
            survey_instances,
            ['716ddcf9-e83a-41ce-855a-120c712df3e0'] * 3,
        )

    def test_collect_survey_instances_skips_invalid_and_uses_instance_id(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys())

        invalid_submission = {'invalid': 'data'}
        submission = dict(submissions[0])
        submission.pop('_uuid', None)
        submission.pop('meta/rootUuid', None)
        submission['meta/instanceID'] = 'instance-123'
        submission['Trace'] = '1 2 3 4;broken'

        survey_instances = export._collect_survey_instances(
            [invalid_submission, submission]
        )

        self.assertEqual(survey_instances, ['instance-123', 'instance-123'])

    def test_normalize_feature_collection_handles_list_and_passthrough(self):
        export = Export.__new__(Export)
        payload = [
            'ignore-me',
            {
                'type': 'FeatureCollection',
                'name': 'nested',
                'features': [
                    {
                        'type': 'Feature',
                        'geometry': {'type': 'Point', 'coordinates': [1, 2, 0]},
                        'properties': {'a': 1},
                    }
                ],
            },
            {
                'type': 'Feature',
                'geometry': {'type': 'Point', 'coordinates': [3, 4, 0]},
                'properties': {'b': 2},
            },
        ]

        normalized = export._normalize_feature_collection(payload)
        self.assertEqual(normalized['type'], 'FeatureCollection')
        self.assertEqual(normalized['name'], 'nested')
        self.assertEqual(len(normalized['features']), 2)
        self.assertEqual(
            export._normalize_feature_collection('passthrough'),
            'passthrough',
        )

    def test_normalize_feature_collection_handles_empty_and_mixed_dict_features(
        self,
    ):
        export = Export.__new__(Export)

        self.assertEqual(
            export._normalize_feature_collection([]),
            {'type': 'FeatureCollection', 'features': []},
        )

        normalized = export._normalize_feature_collection(
            {
                'type': 'FeatureCollection',
                'features': [
                    'raw-value',
                    {
                        'type': 'Feature',
                        'geometry': {'type': 'Point', 'coordinates': [1, 2, 0]},
                        'properties': 'not-a-dict',
                    },
                ],
            }
        )
        self.assertEqual(normalized['features'][0], 'raw-value')
        self.assertEqual(
            normalized['features'][1]['properties'],
            'not-a-dict',
        )

        self.assertEqual(
            export._normalize_feature_collection({'features': 'not-a-list'}),
            {'features': 'not-a-list'},
        )

    def test_style_kml_icon_ignores_styles_without_iconstyle(self):
        export = Export.__new__(Export)
        style = ET.fromstring(
            '<Style xmlns="http://earth.google.com/kml/2.2"></Style>'
        )

        export._style_kml_icon(ET, style, 'http://earth.google.com/kml/2.2')

        namespace = {'kml': 'http://earth.google.com/kml/2.2'}
        self.assertIsNone(style.find('kml:ListStyle', namespace))

    def test_update_placemark_metadata_handles_missing_name_geometry_and_properties(
        self,
    ):
        export = Export.__new__(Export)
        namespace = {'kml': 'http://earth.google.com/kml/2.2'}

        placemark = ET.fromstring(
            '<Placemark xmlns="http://earth.google.com/kml/2.2">'
            '<description>placeholder</description>'
            '</Placemark>'
        )
        export._update_placemark_metadata(
            ET,
            placemark,
            OrderedDict([('a', 1)]),
            None,
            namespace,
        )
        self.assertIsNotNone(placemark.find('kml:ExtendedData', namespace))

        placemark_no_props = ET.fromstring(
            '<Placemark xmlns="http://earth.google.com/kml/2.2">'
            '<description>placeholder</description>'
            '</Placemark>'
        )
        export._update_placemark_metadata(
            ET,
            placemark_no_props,
            OrderedDict(),
            None,
            namespace,
        )
        self.assertIsNone(
            placemark_no_props.find('kml:ExtendedData', namespace)
        )

    def test_kml_export_description_uses_survey_instance(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        export = fp.export(versions=fp.versions.keys())

        submission = dict(submissions[0])
        submission['_uuid'] = '716ddcf9-e83a-41ce-855a-120c712df3e0'

        kml_str = ''.join(export.to_kml([submission], flatten=True))
        root = ET.fromstring(kml_str)

        namespace = {'kml': 'http://earth.google.com/kml/2.2'}
        descriptions = root.findall(
            './/kml:Placemark/kml:description', namespace
        )

        self.assertGreater(len(descriptions), 0)
        for description in descriptions:
            self.assertEqual(
                description.text.strip(),
                'Survey Instance: 716ddcf9-e83a-41ce-855a-120c712df3e0',
            )

    def test_geojson_invalid(self):
        title, schemas, _ = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        self.assertEqual(len(fp.versions), 2)

        # Can't test an invalid `geopoint` by itself; it'll blow up
        # `FormGPSField.format()`
        submissions = [
            {'Trace': '1 2 3 4'},  # Not enough points
            {'Trace': '1 2 3 4;1'},  # Second point is bogus
            {'Trace': '1 2 3 4;1 2 banana'},  # Second point is still bogus
            {'Shape': '1 2 3 4;5 6 7 8;9 10 11 12;13 14 15 16'},  # Not closed
            # The following are okay and must appear in the export
            {'Trace': '1 2 3 4;5 6 7 8'},
            {'Shape': '1 2 3 4;5 6 7 8;9 10 11 12;1 2 3 4'},
        ]
        for s in submissions:
            s[fp.default_version_id_key] = get_first_occurrence(fp.versions)
        export = fp.export(versions=fp.versions.keys())
        geojson_obj = json.loads(
            ''.join(export.to_geojson(submissions, flatten=True))
        )
        assert len(geojson_obj['features']) == 2
        assert geojson_obj['features'][0]['geometry'] == {
            'coordinates': [[2.0, 1.0, 3.0], [6.0, 5.0, 7.0]],
            'type': 'LineString',
        }
        assert geojson_obj['features'][1]['geometry'] == {
            'coordinates': [
                [
                    [2.0, 1.0, 3.0],
                    [10.0, 9.0, 11.0],
                    [6.0, 5.0, 7.0],
                    [2.0, 1.0, 3.0],
                ]
            ],
            'type': 'Polygon',
        }

    def test_geojson_unflattened(self):
        title, schemas, submissions = build_fixture('all_geo_types')
        fp = FormPack(schemas, title)
        assert len(fp.versions) == 2

        export = fp.export(versions=fp.versions.keys())
        geojson_gen = export.to_geojson(submissions, flatten=False)
        geojson_str = ''.join(geojson_gen)

        geojson_obj = json.loads(geojson_str)
        assert len(geojson_obj) == 2
        assert len(geojson_obj[0]['features']) == 3
        geojson_obj_f_types = [
            ft['geometry']['type'] for ft in geojson_obj[0]['features']
        ]
        for f_type in ('Point', 'LineString', 'Polygon'):
            assert f_type in geojson_obj_f_types

        assert geojson_obj == [
            {
                'type': 'FeatureCollection',
                'name': 'I have points, traces, and shapes!',
                'features': [
                    {
                        'type': 'Feature',
                        'geometry': {
                            'type': 'Point',
                            'coordinates': [-76.60869, 39.306938, 11.0],
                        },
                        'properties': {
                            'start': '2019-07-19T18:42:37.313-04:00',
                            'end': '2019-07-19T18:47:10.516-04:00',
                            'Just_a_regular_text_question': 'Greenmount',
                        },
                    },
                    {
                        'type': 'Feature',
                        'geometry': {
                            'type': 'LineString',
                            'coordinates': [
                                [-76.608323, 39.306032, 1.0],
                                [-76.608953, 39.308701, 2.0],
                                [-76.60938, 39.311313, 3.0],
                                [-76.604223, 39.3116, 4.0],
                                [-76.603804, 39.306077, 5.0],
                            ],
                        },
                        'properties': {
                            'start': '2019-07-19T18:42:37.313-04:00',
                            'end': '2019-07-19T18:47:10.516-04:00',
                            'Just_a_regular_text_question': 'Greenmount',
                        },
                    },
                    {
                        'type': 'Feature',
                        'geometry': {
                            'type': 'Polygon',
                            'coordinates': [
                                [
                                    [-76.608294, 39.305938, 0.0],
                                    [-76.603656, 39.306138, 0.0],
                                    [-76.604171, 39.31155, 0.0],
                                    [-76.609332, 39.311288, 0.0],
                                    [-76.609211, 39.309365, 0.0],
                                    [-76.608294, 39.305938, 0.0],
                                ]
                            ],
                        },
                        'properties': {
                            'start': '2019-07-19T18:42:37.313-04:00',
                            'end': '2019-07-19T18:47:10.516-04:00',
                            'Just_a_regular_text_question': 'Greenmount',
                        },
                    },
                ],
            },
            {
                'type': 'FeatureCollection',
                'name': 'I have points, traces, and shapes!',
                'features': [
                    {
                        'type': 'Feature',
                        'geometry': {
                            'type': 'Point',
                            'coordinates': [-58.442238, -34.631098, 0.0],
                        },
                        'properties': {
                            'start': '2019-07-19T18:49:05.982-04:00',
                            'end': '2019-07-19T19:03:07.602-04:00',
                            'Just_a_regular_text_question': 'Chacabuco',
                        },
                    },
                    {
                        'type': 'Feature',
                        'geometry': {
                            'type': 'LineString',
                            'coordinates': [
                                [-58.44218, -34.631089, 0.0],
                                [-58.439112, -34.635079, 0.0],
                                [-58.445635, -34.636562, 0.0],
                                [-58.44713, -34.634929, 0.0],
                            ],
                        },
                        'properties': {
                            'start': '2019-07-19T18:49:05.982-04:00',
                            'end': '2019-07-19T19:03:07.602-04:00',
                            'Just_a_regular_text_question': 'Chacabuco',
                        },
                    },
                    {
                        'type': 'Feature',
                        'geometry': {
                            'type': 'Polygon',
                            'coordinates': [
                                [
                                    [-58.447229, -34.6347, 0.0],
                                    [-58.445613, -34.636607, 0.0],
                                    [-58.438946, -34.635194, 0.0],
                                    [-58.442056, -34.631063, 0.0],
                                    [-58.447229, -34.6347, 0.0],
                                ]
                            ],
                        },
                        'properties': {
                            'start': '2019-07-19T18:49:05.982-04:00',
                            'end': '2019-07-19T19:03:07.602-04:00',
                            'Just_a_regular_text_question': 'Chacabuco',
                        },
                    },
                    {
                        'type': 'Feature',
                        'geometry': {
                            'type': 'Point',
                            'coordinates': [-58.355287, -34.619206, 0.0],
                        },
                        'properties': {
                            'start': '2019-07-19T18:49:05.982-04:00',
                            'end': '2019-07-19T19:03:07.602-04:00',
                            'Just_a_regular_text_question': 'Chacabuco',
                        },
                    },
                ],
            },
        ]

    def test_parse_one_submission_caches_version_results(self):
        form = {
            'title': 'Many versions',
            'id_string': 'many_versions',
            'versions': [
                {
                    'id_string': 'many_versions',
                    'version': 'v1',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'qv1', 'label': 'q'}
                        ]
                    },
                },
                {
                    'id_string': 'many_versions',
                    'version': 'v2',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'qv2', 'label': 'q'}
                        ]
                    },
                },
                {
                    'id_string': 'many_versions',
                    'version': 'v3',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'qv3', 'label': 'q'}
                        ]
                    },
                },
            ],
        }

        def create_submission_from_versions(version_ids):
            submission = {'_uuid': str(uuid.uuid4())}
            if 'v1' in version_ids:
                submission['qv1'] = 'answer1'
                submission['__version__'] = 'v1'
            if 'v2' in version_ids:
                submission['qv2'] = 'answer2'
                submission['__version__'] = 'v2'
            if 'v3' in version_ids:
                submission['qv3'] = 'answer3'
                submission['__version__'] = 'v3'
            submission['meta/formVersions'] = ' '.join(version_ids)
            return submission

        submissions = []
        for versions_set in [
            ['v1'],
            ['v2'],
            ['v3'],
            ['v1', 'v3'],
            ['v2', 'v3'],
            ['v1', 'v2'],
            ['v1', 'v2', 'v3'],
        ]:
            # 2 submissions per version combination
            submissions.append(create_submission_from_versions(versions_set))
            submissions.append(create_submission_from_versions(versions_set))

        fp = FormPack(form['versions'], form['title'])
        export = fp.export(versions=fp.versions.keys())
        with patch.object(
            export,
            'create_synthetic_version',
            return_value=FormSection(name='Many versions'),
        ) as mock_synthetic_version:
            export.to_dict(submissions)
        # only called once per version combination
        assert len(mock_synthetic_version.mock_calls) == 7
        called_version_numbers = [
            [v.id for v in call.args[0]]
            for call in mock_synthetic_version.mock_calls
        ]
        assert called_version_numbers == [
            ['v1'],
            ['v2'],
            ['v3'],
            ['v1', 'v3'],
            ['v2', 'v3'],
            ['v1', 'v2'],
            ['v1', 'v2', 'v3'],
        ]

    def test_submission_edited_with_multiple_versions(self):
        form = {
            'title': 'Many versions',
            'id_string': 'many_versions',
            'versions': [
                {
                    'id_string': 'many_versions',
                    'version': 'v1',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'qv1', 'label': 'q'}
                        ]
                    },
                },
                {
                    'id_string': 'many_versions',
                    'version': 'v2',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'qv2', 'label': 'q'}
                        ]
                    },
                },
            ],
        }
        submission = {
            '_uuid': str(uuid.uuid4()),
            'qv1': 'answer1',
            'qv2': 'answer2',
            '__version__': 'v1',
            'meta/formVersions': 'v1 v2',
        }

        fp = FormPack(form['versions'], form['title'])
        export = fp.export(versions=fp.versions.keys())
        result = export.to_dict([submission])
        assert result == {
            'Many versions': {
                'fields': ['qv2', 'qv1'],
                'data': [['answer2', 'answer1']],
            }
        }

    def test_submission_edited_with_non_repeating_groups(self):
        form = {
            'title': 'Many versions',
            'id_string': 'many_versions',
            'versions': [
                {
                    'id_string': 'many_versions',
                    'version': 'v1',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'q1', 'label': 'q'},
                        ]
                    },
                },
                # move question into non-repeating group
                {
                    'id_string': 'many_versions',
                    'version': 'v2',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'name': 'group1', 'type': 'begin_group'},
                            {'type': 'text', 'name': 'q1', 'label': 'q'},
                            {'type': 'end_group'},
                        ]
                    },
                },
            ],
        }
        submission = {
            # original version was v1, edited with v2
            '_uuid': str(uuid.uuid4()),
            'q1': 'answer1',
            'group1/q1': 'newer answer1',
            '__version__': 'v1',
            'meta/formVersions': 'v1 v2',
        }

        fp = FormPack(form['versions'], form['title'])
        export = fp.export(versions=fp.versions.keys())
        result = export.to_dict([submission])
        assert result == {
            'Many versions': {
                'fields': ['q1'],
                'data': [['newer answer1']],
            }
        }

    def test_submission_edited_with_repeating_groups(self):
        form = {
            'title': 'Many versions',
            'id_string': 'many_versions',
            'versions': [
                {
                    'id_string': 'many_versions',
                    'version': 'v1',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'q1', 'label': 'q1'},
                            {'name': 'rg', 'type': 'begin_repeat'},
                            {'type': 'text', 'name': 'rq1', 'label': 'rq1'},
                            {'type': 'end_repeat'},
                        ]
                    },
                },
                # add question, move repeating group into non-repeating group
                {
                    'id_string': 'many_versions',
                    'version': 'v2',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'q2', 'label': 'q2'},
                            {'name': 'nrg', 'type': 'begin_group'},
                            {'name': 'rg', 'type': 'begin_repeat'},
                            {'type': 'text', 'name': 'rq1', 'label': 'rq1'},
                            {'type': 'end_repeat'},
                            {'type': 'end_group'},
                        ]
                    },
                },
            ],
        }
        submission = {
            # original version was v1, edited with v2 but groups remained the same
            # (only answer to new question was added)
            '_uuid': str(uuid.uuid4()),
            'q1': 'answer1',
            'q2': 'answer2',
            'rg': [
                {'rg/rq1': 'old repeating answer 1'},
                {'rg/rq1': 'old repeating answer 2'},
            ],
            '__version__': 'v1',
            'meta/formVersions': 'v1 v2',
        }

        fp = FormPack(form['versions'], form['title'])
        export = fp.export(versions=fp.versions.keys())
        result = export.to_dict([submission])
        assert dict(result) == {
            'Many versions': {
                'fields': ['q2', 'q1', '_index'],
                'data': [['answer2', 'answer1', 1]],
            },
            'rg': {
                'fields': ['rq1', '_parent_table_name', '_parent_index'],
                'data': [
                    ['old repeating answer 1', 'Many versions', 1],
                    ['old repeating answer 2', 'Many versions', 1],
                ],
            },
        }

    def test_older_version_rows_use_choices_from_all_versions(self):
        def version(version_id, coffees):
            return {
                'version': version_id,
                'content': {
                    'survey': [
                        {
                            'type': 'select_one coffee',
                            'name': 'favorite_coffee',
                            'label': 'Favorite coffee',
                        },
                        {
                            'type': 'select_multiple coffee',
                            'name': 'coffees_tried',
                            'label': 'Coffees tried',
                        },
                    ],
                    'choices': [
                        {'list_name': 'coffee', 'name': name, 'label': label}
                        for name, label in coffees
                    ],
                },
            }

        french = ('french', 'French')
        italian = ('italian', 'Italian')
        british = ('british', 'British')
        fp = FormPack(
            [
                version('v1', [french, italian]),
                version('v2', [french]),
                version('v3', [french, british]),
            ]
        )
        submissions = [
            # `british` was only added in v3, e.g. by a bulk edit, which
            # leaves `__version__` alone
            {
                'favorite_coffee': 'british',
                'coffees_tried': 'french british',
                '__version__': 'v1',
            },
            # `italian` was removed in v2
            {
                'favorite_coffee': 'italian',
                'coffees_tried': 'italian',
                '__version__': 'v2',
            },
        ]
        export = fp.export(versions=fp.versions.keys(), lang=UNTRANSLATED)
        result = export.to_dict(submissions)['Submissions']
        rows = [dict(zip(result['fields'], row)) for row in result['data']]
        assert [
            (
                row['Favorite coffee'],
                row['Coffees tried'],
                row['Coffees tried/British'],
                row['Coffees tried/Italian'],
            )
            for row in rows
        ] == [
            ('British', 'French British', '1', '0'),
            ('Italian', 'Italian', '0', '1'),
        ]

    def test_geojson_and_kml_with_multiple_versions(self):
        form = {
            'title': 'Many versions',
            'id_string': 'many_versions',
            'versions': [
                {
                    'id_string': 'many_versions',
                    'version': 'v1',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'q1', 'label': 'Q1'},
                            {
                                'type': 'geopoint',
                                'name': 'location_1',
                                'label': 'Location 1',
                            },
                        ]
                    },
                },
                {
                    'id_string': 'many_versions',
                    'version': 'v2',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'q1', 'label': 'Q1'},
                            {'name': 'group1', 'type': 'begin_group'},
                            {
                                'type': 'geopoint',
                                'name': 'location_1',
                                'label': 'Location 1',
                            },
                            {'type': 'end_group'},
                            {
                                'type': 'geopoint',
                                'name': 'location_2',
                                'label': 'Location 2',
                            },
                            {'type': 'text', 'name': 'q2', 'label': 'Q2'},
                        ]
                    },
                },
            ],
        }
        submission = {
            '_uuid': 'sub-multi-geo-1',
            'q1': 'answer1',
            'location_1': '10.0 20.0 30.0 5.0',
            'location_2': '40.0 50.0 60.0 5.0',
            'q2': 'answer2',
            '__version__': 'v1',
            'meta/formVersions': 'v1 v2',
        }

        fp = FormPack(form['versions'], form['title'])
        export = fp.export(versions=fp.versions.keys(), hierarchy_in_labels=True)

        geojson_obj = json.loads(
            ''.join(export.to_geojson([submission], flatten=True))
        )
        assert geojson_obj == {
            'type': 'FeatureCollection',
            'name': 'Many versions',
            'features': [
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [20.0, 10.0, 30.0],
                    },
                    'properties': {'q1': 'answer1', 'q2': 'answer2'},
                },
                {
                    'type': 'Feature',
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [50.0, 40.0, 60.0],
                    },
                    'properties': {'q1': 'answer1', 'q2': 'answer2'},
                },
            ],
        }

        kml_str = ''.join(export.to_kml([submission], flatten=True))
        root = ET.fromstring(kml_str)
        namespace = {'kml': 'http://earth.google.com/kml/2.2'}
        placemarks = root.findall('.//kml:Placemark', namespace)
        assert len(placemarks) == 2
        for placemark in placemarks:
            description = placemark.find('kml:description', namespace)
            assert 'Survey Instance: sub-multi-geo-1' in description.text
            data_items = {
                data_el.get('name'): data_el.find('kml:value', namespace).text
                for data_el in placemark.findall(
                    'kml:ExtendedData/kml:Data', namespace
                )
            }
            assert data_items == {'q1': 'answer1', 'q2': 'answer2'}

    def test_child_repeat_moved_to_root_preserves_parent_link(self):
        form = {
            'title': 'Many versions',
            'id_string': 'many_versions',
            'versions': [
                {
                    'id_string': 'many_versions',
                    'version': 'v1',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'name': 'p', 'type': 'begin_repeat'},
                            {'name': 'pq', 'type': 'text'},
                            {'name': 'c', 'type': 'begin_repeat'},
                            {'name': 'cq', 'type': 'text'},
                            {'type': 'end_repeat'},
                            {'type': 'end_repeat'},
                        ]
                    },
                },
                {
                    'id_string': 'many_versions',
                    'version': 'v2',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'name': 'q_top', 'type': 'text'},
                            {'name': 'p', 'type': 'begin_repeat'},
                            {'name': 'pq', 'type': 'text'},
                            {'type': 'end_repeat'},
                            {'name': 'c', 'type': 'begin_repeat'},
                            {'name': 'cq', 'type': 'text'},
                            {'type': 'end_repeat'},
                        ]
                    },
                },
            ],
        }
        submission = {
            '_uuid': str(uuid.uuid4()),
            'q_top': 'top answer',
            'p': [
                {
                    'p/pq': 'parent 1',
                    'p/c': [
                        {'p/c/cq': 'child 1a'},
                        {'p/c/cq': 'child 1b'},
                    ],
                },
                {
                    'p/pq': 'parent 2',
                    'p/c': [
                        {'p/c/cq': 'child 2a'},
                    ],
                },
            ],
            'c': [
                {'c/cq': 'root child'},
            ],
            '__version__': 'v1',
            'meta/formVersions': 'v1 v2',
        }

        fp = FormPack(form['versions'], form['title'])
        export = fp.export(versions=fp.versions.keys())
        result = export.to_dict([submission])
        assert dict(result) == {
            'Many versions': {
                'fields': ['q_top', '_index'],
                'data': [['top answer', 1]],
            },
            'p': {
                'fields': ['pq', '_index', '_parent_table_name', '_parent_index'],
                'data': [
                    ['parent 1', 1, 'Many versions', 1],
                    ['parent 2', 2, 'Many versions', 1],
                ],
            },
            'c': {
                'fields': ['cq', '_parent_table_name', '_parent_index'],
                'data': [
                    ['child 1a', 'p', 1],
                    ['child 1b', 'p', 1],
                    ['child 2a', 'p', 2],
                    ['root child', 'Many versions', 1],
                ],
            },
        }

    def test_filter_fields_with_moved_question_across_versions(self):
        form = {
            'title': 'Many versions',
            'id_string': 'many_versions',
            'versions': [
                {
                    'id_string': 'many_versions',
                    'version': 'v1',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'type': 'text', 'name': 'q1'},
                            {'type': 'text', 'name': 'q_other'},
                        ]
                    },
                },
                {
                    'id_string': 'many_versions',
                    'version': 'v2',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'name': 'group1', 'type': 'begin_group'},
                            {'type': 'text', 'name': 'q1'},
                            {'type': 'end_group'},
                            {'type': 'text', 'name': 'q_other'},
                        ]
                    },
                },
                {
                    'id_string': 'many_versions',
                    'version': 'v3',
                    'version_id_key': '__version__',
                    'content': {
                        'survey': [
                            {'name': 'group2', 'type': 'begin_group'},
                            {'type': 'text', 'name': 'q1'},
                            {'type': 'end_group'},
                            {'type': 'text', 'name': 'q_other'},
                        ]
                    },
                },
            ],
        }
        submissions = [
            {'q1': 'ans_v1', 'q_other': 'other1', '__version__': 'v1'},
            {
                'group1/q1': 'ans_v2',
                'q_other': 'other2',
                '__version__': 'v1',
                'meta/formVersions': 'v1 v2',
            },
            {'group2/q1': 'ans_v3', 'q_other': 'other3', '__version__': 'v3'},
        ]

        fp = FormPack(form['versions'], form['title'])
        export = fp.export(
            versions=fp.versions.keys(), filter_fields=['group2/q1']
        )
        result = export.to_dict(submissions)
        assert dict(result) == {
            'Many versions': {
                'fields': ['q1'],
                'data': [['ans_v1'], ['ans_v2'], ['ans_v3']],
            }
        }


@ddt
class TestCreateSyntheticVersion(unittest.TestCase):
    def _flatten_result(self, result_node):
        # whoo dft
        def dft(root_node, result):
            result.append(root_node)
            for child_section in root_node.children:
                result.extend(dft(child_section, []))
            for field in root_node.fields.values():
                result.append(field)
            return result

        return dft(result_node, [])

    def test_synthetic_version(self):
        fp = FormPack(
            [
                # 1 top-level question, 1 non-repeating group, 1 repeating group
                {
                    'content': {
                        'survey': [
                            {'name': 'top_level_q1', 'type': 'text'},
                            {'name': 'non_repeating_g1', 'type': 'begin_group'},
                            {'name': 'non_repeating_q1', 'type': 'text'},
                            {'type': 'end_group'},
                            {'name': 'repeating_g1', 'type': 'begin_repeat'},
                            {'name': 'repeating_q1', 'type': 'text'},
                            {'type': 'end_repeat'},
                        ]
                    },
                    'version': 'v1',
                },
                # replace text questions (ie remove previous question and add another)
                {
                    'content': {
                        'survey': [
                            {'name': 'top_level_q2', 'type': 'text'},
                            {'name': 'non_repeating_g1', 'type': 'begin_group'},
                            {'name': 'non_repeating_q2', 'type': 'text'},
                            {'type': 'end_group'},
                            {'name': 'repeating_g1', 'type': 'begin_repeat'},
                            {'name': 'repeating_q2', 'type': 'text'},
                            {'type': 'end_repeat'},
                        ]
                    },
                    'version': 'v2',
                },
                # replace entire groups
                {
                    'content': {
                        'survey': [
                            {'name': 'top_level_q2', 'type': 'text'},
                            {'name': 'non_repeating_g2', 'type': 'begin_group'},
                            {'name': 'non_repeating_q3', 'type': 'text'},
                            {'type': 'end_group'},
                            {'name': 'repeating_g2', 'type': 'begin_repeat'},
                            {'name': 'repeating_q3', 'type': 'text'},
                            {'type': 'end_repeat'},
                        ]
                    },
                    'version': 'v3',
                },
            ]
        )
        export_obj = fp.export(versions=fp.versions.keys())
        new_version_root = export_obj.create_synthetic_version(
            export_obj.versions.values()
        )
        result = self._flatten_result(new_version_root)
        result = [{'name': node.name, 'path': node.path} for node in result]
        assert result == [
            {'name': 'Submissions', 'path': 'Submissions'},
            # newest repeating group
            {'name': 'repeating_g2', 'path': 'repeating_g2'},
            {'name': 'repeating_q3', 'path': 'repeating_g2/repeating_q3'},
            # older repeating group
            {'name': 'repeating_g1', 'path': 'repeating_g1'},
            # newer repeating question
            {'name': 'repeating_q2', 'path': 'repeating_g1/repeating_q2'},
            # older repeating question
            {'name': 'repeating_q1', 'path': 'repeating_g1/repeating_q1'},
            # newest top-level question
            {'name': 'top_level_q2', 'path': 'top_level_q2'},
            # newest non-repeating group (fields only, no group node)
            {
                'name': 'non_repeating_q3',
                'path': 'non_repeating_g2/non_repeating_q3',
            },
            # older top-level question
            {'name': 'top_level_q1', 'path': 'top_level_q1'},
            # newer non-repeating question
            {
                'name': 'non_repeating_q2',
                'path': 'non_repeating_g1/non_repeating_q2',
            },
            # older non-repeating question
            {
                'name': 'non_repeating_q1',
                'path': 'non_repeating_g1/non_repeating_q1',
            },
        ]

    # True = moving into non_repeating, False=moving out of non_repeating
    @data(True, False)
    def test_move_repeating_group(self, moving_into_non_repeating):
        out_of_non_repeating_group = [
            {'name': 'repeating_g1', 'type': 'begin_repeat'},
            {'name': 'repeating_q1', 'type': 'text'},
            {'type': 'end_repeat'},
        ]
        in_non_repeating_group = [
            {'name': 'non_repeating_g1', 'type': 'begin_group'},
            {'name': 'repeating_g1', 'type': 'begin_repeat'},
            {'name': 'repeating_q1', 'type': 'text'},
            {'type': 'end_repeat'},
            {'type': 'end_group'},
        ]
        in_group_path = 'non_repeating_g1/repeating_g1'
        out_group_path = 'repeating_g1'
        v1_survey = (
            out_of_non_repeating_group
            if moving_into_non_repeating
            else in_non_repeating_group
        )
        v2_survey = (
            in_non_repeating_group
            if moving_into_non_repeating
            else out_of_non_repeating_group
        )

        fp = FormPack(
            [
                # single top-level repeating group
                {
                    'content': {'survey': v1_survey},
                    'version': 'v1',
                },
                {
                    'content': {'survey': v2_survey},
                    'version': 'v2',
                },
            ]
        )
        export_obj = fp.export(versions=fp.versions.keys())
        new_version_root = export_obj.create_synthetic_version(
            export_obj.versions.values()
        )
        result = self._flatten_result(new_version_root)
        result = [
            {
                'name': node.name,
                'path': node.path,
                'previous_xpaths': list(node.previous_xpaths),
            }
            for node in result
        ]

        expected_new_path = (
            in_group_path if moving_into_non_repeating else out_group_path
        )
        expected_old_path = (
            out_group_path if moving_into_non_repeating else in_group_path
        )

        assert result == [
            {
                'name': 'Submissions',
                'path': 'Submissions',
                'previous_xpaths': [],
            },
            {
                'name': 'repeating_g1',
                'path': expected_new_path,
                'previous_xpaths': [expected_old_path],
            },
            {
                'name': 'repeating_q1',
                'path': f'{expected_new_path}/repeating_q1',
                'previous_xpaths': [f'{expected_old_path}/repeating_q1'],
            },
        ]

    def _assert_sections_point_into_synthetic_tree(self, fp):
        export_obj = fp.export(versions=fp.versions.keys())
        new_version_root = export_obj.create_synthetic_version(
            list(export_obj.versions.values())
        )

        def walk(section):
            yield section
            for child in section.children:
                yield from walk(child)

        def shape(hierarchy):
            return [
                None if node is None else (type(node).__name__, node.name)
                for node in hierarchy
            ]

        synthetic_sections = list(walk(new_version_root))
        for section in synthetic_sections:
            # the section copied is from the newest version that defines it
            original = next(
                version.sections[section.name]
                for version in reversed(fp.versions.values())
                if section.name in version.sections
            )
            # same shape as the original, including the root's leading None
            assert shape(section.hierarchy) == shape(original.hierarchy)
            assert section.hierarchy[-1] is section
            # every section pointer stays inside the synthetic tree
            ancestors = [
                node
                for node in section.hierarchy[:-1]
                if isinstance(node, FormSection)
            ]
            for ancestor in ancestors:
                assert any(ancestor is s for s in synthetic_sections)
            assert section.parent is (ancestors[-1] if ancestors else None)

    def test_synthetic_hierarchy_with_moved_and_old_only_repeats(self):
        fp = FormPack(
            [
                {
                    'content': {
                        'survey': [
                            {'name': 'old_repeating_g', 'type': 'begin_repeat'},
                            {'name': 'old_repeating_q', 'type': 'text'},
                            {'type': 'end_repeat'},
                            {'name': 'repeating_g1', 'type': 'begin_repeat'},
                            {'name': 'repeating_q1', 'type': 'text'},
                            {'type': 'end_repeat'},
                        ]
                    },
                    'version': 'v1',
                },
                # drop one repeating group, move the other into a group
                {
                    'content': {
                        'survey': [
                            {'name': 'non_repeating_g1', 'type': 'begin_group'},
                            {'name': 'repeating_g1', 'type': 'begin_repeat'},
                            {'name': 'repeating_q1', 'type': 'text'},
                            {'type': 'end_repeat'},
                            {'type': 'end_group'},
                        ]
                    },
                    'version': 'v2',
                },
            ]
        )
        self._assert_sections_point_into_synthetic_tree(fp)

    def test_synthetic_hierarchy_keeps_group_named_like_old_repeat(self):
        fp = FormPack(
            [
                {
                    'content': {
                        'survey': [
                            {'name': 'g1', 'type': 'begin_repeat'},
                            {'name': 'repeating_q1', 'type': 'text'},
                            {'type': 'end_repeat'},
                        ]
                    },
                    'version': 'v1',
                },
                # `g1` is now a non-repeating group around a repeating group
                {
                    'content': {
                        'survey': [
                            {'name': 'g1', 'type': 'begin_group'},
                            {'name': 'repeating_g2', 'type': 'begin_repeat'},
                            {'name': 'repeating_q2', 'type': 'text'},
                            {'type': 'end_repeat'},
                            {'type': 'end_group'},
                        ]
                    },
                    'version': 'v2',
                },
            ]
        )
        self._assert_sections_point_into_synthetic_tree(fp)
