# coding: utf-8
import json
import unittest

from formpack import FormPack
from .fixtures import build_fixture


class TestAutoReport(unittest.TestCase):
    maxDiff = None

    def assertDictEquals(self, arg1, arg2):
        def _j(arg):
            return json.dumps(arg, indent=4, sort_keys=True)

        assert _j(arg1) == _j(arg2)

    def test_list_fields_on_packs(self):

        title, schemas, _ = build_fixture('restaurant_profile')
        fp = FormPack(schemas, title)

        fields = fp.get_fields_for_versions()

        field_names = [field.name for field in fields]
        assert field_names == ['restaurant_name', 'location', 'eatery_type']

        field_types = [field.__class__.__name__ for field in fields]
        assert ' '.join(field_types) == ' '.join(
            ['TextField', 'FormGPSField', 'FormChoiceFieldWithMultipleSelect']
        )

    def test_list_fields_from_many_versions_on_packs(self):

        title, schemas, submissions = build_fixture('site_inspection')
        fp = FormPack(schemas, title)
        self.assertEqual(len(fp.versions), 5)

        fields = {
            field.name: field
            for field in fp.get_fields_for_versions(fp.versions.keys())
        }
        field_names = sorted(fields.keys())
        self.assertListEqual(
            field_names,
            [
                'did_you_find_the_site',
                'inspector',
                'is_plant_life_encroaching',
                'is_the_gate_secure',
                'ping',
                'please_rate_the_impact_of_any_defects_observed',
                'rssi',
                'was_there_damage_to_the_site',
                'was_there_damage_to_the_site_dupe',
            ],
        )
        field_types = [fields[name].__class__.__name__ for name in field_names]
        self.assertListEqual(
            field_types,
            [
                'FormChoiceField',
                'TextField',
                'FormChoiceField',
                'FormChoiceField',
                'NumField',
                'FormChoiceField',
                'NumField',
                'FormChoiceField',
                'FormChoiceField',
            ],
        )

    def test_simple_report(self):

        title, schemas, submissions = build_fixture('restaurant_profile')
        fp = FormPack(schemas, title)

        report = fp.autoreport()
        stats = report.get_stats(submissions, lang='french')

        assert stats.submissions_count == 4

        stats = [(str(repr(f)), n, d) for f, n, d in stats]

        expected = [
            (
                "<TextField name='restaurant_name' type='text'>",
                'nom du restaurant',
                {
                    'frequency': [
                        ('Taco Truck', 1),
                        ('Harvest', 1),
                        ('Wololo', 1),
                        ('Los pollos hermanos', 1),
                    ],
                    'not_provided': 0,
                    'percentage': [
                        ('Taco Truck', 25.00),
                        ('Harvest', 25.00),
                        ('Wololo', 25.00),
                        ('Los pollos hermanos', 25.00),
                    ],
                    'provided': 4,
                    'show_graph': False,
                    'total_count': 4,
                },
            ),
            (
                "<FormGPSField name='location' type='geopoint'>",
                'lieu',
                {
                    'not_provided': 0,
                    'provided': 4,
                    'show_graph': False,
                    'total_count': 4,
                },
            ),
            (
                "<FormChoiceFieldWithMultipleSelect name='eatery_type' type='select_multiple'>",
                'type de restaurant',
                {
                    'frequency': [
                        ('traditionnel', 2),
                        ('avec vente \xe0 emporter', 1),
                    ],
                    'not_provided': 1,
                    'percentage': [
                        ('traditionnel', 50.00),
                        ('avec vente \xe0 emporter', 25.00),
                    ],
                    'provided': 3,
                    'show_graph': True,
                    'total_count': 4,
                },
            ),
        ]

        for i, stat in enumerate(stats):
            assert stat == expected[i]

    @unittest.skip('TODO: fix the autoreport so this test passes')
    def test_simple_multi_version_report(self):
        title, schemas, submissions = build_fixture('site_inspection')
        fp = FormPack(schemas, title)

        report = fp.autoreport(versions=fp.versions.keys())
        stats = report.get_stats(submissions)

        self.assertEqual(stats.submissions_count, 10)

        stats = [(repr(f), n, d) for f, n, d in stats]

        self.assertListEqual(
            stats,
            [
                (
                    "<TextField name='inspector' type='text'>",
                    'inspector',
                    {
                        'frequency': [('burger', 5), ('clouseau', 5)],
                        'not_provided': 0,
                        'percentage': [('burger', 50.0), ('clouseau', 50.0)],
                        'provided': 10,
                        'show_graph': False,
                        'total_count': 10,
                    },
                ),
                (
                    "<FormChoiceField name='did_you_find_the_site' type='select_one'>",
                    'did_you_find_the_site',
                    {
                        'frequency': [(0, 4), (1, 4), ('yes', 1), ('no', 1)],
                        'not_provided': 0,
                        'percentage': [
                            (0, 40.0),
                            (1, 40.0),
                            ('yes', 10.0),
                            ('no', 10.0),
                        ],
                        'provided': 10,
                        'show_graph': True,
                        'total_count': 10,
                    },
                ),
                (
                    "<FormChoiceField name='was_there_damage_to_the_site' type='select_one'>",
                    'was_there_damage_to_the_site',
                    {
                        'frequency': [(0, 2), (1, 2), ('yes', 1)],
                        'not_provided': 5,
                        'percentage': [(0, 40.0), (1, 40.0), ('yes', 20.0)],
                        'provided': 5,
                        'show_graph': True,
                        'total_count': 10,
                    },
                ),
                (
                    "<FormChoiceField name='was_there_damage_to_the_site_dupe' type='select_one'>",
                    'was_there_damage_to_the_site_dupe',
                    {
                        'frequency': [(1, 1), ('yes', 1)],
                        'not_provided': 8,
                        'percentage': [(1, 50.0), ('yes', 50.0)],
                        'provided': 2,
                        'show_graph': True,
                        'total_count': 10,
                    },
                ),
                (
                    "<NumField name='ping' type='integer'>",
                    'ping',
                    {
                        'mean': 238.4,
                        'median': 123,
                        'mode': '*',
                        'not_provided': 5,
                        'provided': 5,
                        'show_graph': False,
                        'stdev': 255.77392361224003,
                        'total_count': 10,
                    },
                ),
                (
                    "<NumField name='rssi' type='integer'>",
                    'rssi',
                    {
                        'mean': 63.8,
                        'median': '65',
                        'mode': '*',
                        'not_provided': 5,
                        'provided': 5,
                        'show_graph': False,
                        'stdev': 35.22357165308481,
                        'total_count': 10,
                    },
                ),
                (
                    "<FormChoiceField name='is_the_gate_secure' type='select_one'>",
                    'is_the_gate_secure',
                    {
                        'frequency': [(0, 2), (1, 2), ('no', 1)],
                        'not_provided': 5,
                        'percentage': [(0, 40.0), (1, 40.0), ('no', 20.0)],
                        'provided': 5,
                        'show_graph': True,
                        'total_count': 10,
                    },
                ),
                (
                    "<FormChoiceField name='is_plant_life_encroaching' type='select_one'>",
                    'is_plant_life_encroaching',
                    {
                        'frequency': [(0, 1), (1, 3), ('yes', 1)],
                        'not_provided': 5,
                        'percentage': [(0, 20.0), (1, 60.0), ('yes', 20.0)],
                        'provided': 5,
                        'show_graph': True,
                        'total_count': 10,
                    },
                ),
                (
                    "<FormChoiceField name='please_rate_the_impact_of_any_defects_observed' type='select_one'>",
                    'please_rate_the_impact_of_any_defects_observed',
                    {
                        'frequency': [
                            ('moderate', 4),
                            ('severe', 3),
                            ('low', 3),
                        ],
                        'not_provided': 0,
                        'percentage': [
                            ('moderate', 40.0),
                            ('severe', 30.0),
                            ('low', 30.0),
                        ],
                        'provided': 10,
                        'show_graph': True,
                        'total_count': 10,
                    },
                ),
            ],
        )

    def test_rich_report(self):

        title, schemas, submissions = build_fixture('auto_report')
        fp = FormPack(schemas, title)

        report = fp.autoreport()
        stats = report.get_stats(submissions)

        assert stats.submissions_count == 6

        stats = [(str(repr(f)), n, d) for f, n, d in stats]

        expected = [
            (
                "<TextField name='restaurant_name' type='text'>",
                'restaurant_name',
                {
                    'frequency': [
                        ('Felipes', 2),
                        ('The other one', 2),
                        ('That one', 1),
                    ],
                    'not_provided': 1,
                    'percentage': [
                        ('Felipes', 33.33),
                        ('The other one', 33.33),
                        ('That one', 16.67),
                    ],
                    'provided': 5,
                    'show_graph': False,
                    'total_count': 6,
                },
            ),
            (
                "<FormGPSField name='location' type='geopoint'>",
                'location',
                {
                    'not_provided': 1,
                    'provided': 5,
                    'show_graph': False,
                    'total_count': 6,
                },
            ),
            (
                "<DateField name='when' type='date'>",
                'when',
                {
                    'frequency': [
                        ('2001-01-01', 2),
                        ('2002-01-01', 2),
                        ('2003-01-01', 1),
                    ],
                    'not_provided': 1,
                    'percentage': [
                        ('2001-01-01', 33.33),
                        ('2002-01-01', 33.33),
                        ('2003-01-01', 16.67),
                    ],
                    'provided': 5,
                    'show_graph': True,
                    'total_count': 6,
                },
            ),
            (
                "<NumField name='howmany' type='integer'>",
                'howmany',
                {
                    'mean': 1.6,
                    'median': 2,
                    'mode': 2,
                    'not_provided': 1,
                    'provided': 5,
                    'show_graph': False,
                    'stdev': 0.5477225575051661,
                    'total_count': 6,
                },
            ),
        ]
        for i, stat in enumerate(stats):
            assert stat == expected[i]

    def test_rich_report_or_other(self):

        title, schemas, submissions = build_fixture('or_other')
        fp = FormPack(schemas, title)

        report = fp.autoreport()
        stats = report.get_stats(submissions)

        assert stats.submissions_count == 3

        stats = [(str(repr(f)), n, d) for f, n, d in stats]

        expected = [
            (
                "<FormChoiceField name='fav_emperor' type='select_one'>",
                'fav_emperor',
                {
                    'total_count': 3,
                    'not_provided': 0,
                    'provided': 3,
                    'show_graph': True,
                    'frequency': [('other', 2), ('augustus', 1)],
                    'percentage': [('other', 66.67), ('augustus', 33.33)],
                },
            ),
            (
                "<TextField name='fav_emperor_other' type='text'>",
                'fav_emperor_other',
                {
                    'total_count': 3,
                    'not_provided': 1,
                    'provided': 2,
                    'show_graph': False,
                    'frequency': [('Nero', 1), ('Marcus Aurelius', 1)],
                    'percentage': [('Nero', 33.33), ('Marcus Aurelius', 33.33)],
                },
            ),
            (
                "<FormChoiceFieldWithMultipleSelect name='fav_emperors' type='select_multiple'>",
                'fav_emperors',
                {
                    'total_count': 3,
                    'not_provided': 0,
                    'provided': 3,
                    'show_graph': True,
                    'frequency': [
                        ('julius', 2),
                        ('caligula', 1),
                        ('other', 1),
                        ('tiberius', 1),
                        ('augustus', 1),
                    ],
                    'percentage': [
                        ('julius', 66.67),
                        ('caligula', 33.33),
                        ('other', 33.33),
                        ('tiberius', 33.33),
                        ('augustus', 33.33),
                    ],
                },
            ),
            (
                "<TextField name='fav_emperors_other' type='text'>",
                'fav_emperors_other',
                {
                    'total_count': 3,
                    'not_provided': 2,
                    'provided': 1,
                    'show_graph': False,
                    'frequency': [('Commodus', 1)],
                    'percentage': [('Commodus', 33.33)],
                },
            ),
        ]
        for i, stat in enumerate(stats):
            assert stat == expected[i]

    def test_disaggregate(self):

        title, schemas, submissions = build_fixture('auto_report')

        fp = FormPack(schemas, title)

        report = fp.autoreport()
        stats = report.get_stats(submissions, split_by='when')

        assert stats.submissions_count == 6

        stats = [(str(repr(f)), n, d) for f, n, d in stats]

        expected = [
            (
                "<TextField name='restaurant_name' type='text'>",
                'restaurant_name',
                {
                    'not_provided': 1,
                    'provided': 5,
                    'show_graph': False,
                    'total_count': 6,
                    'values': [
                        (
                            'Felipes',
                            {
                                'frequency': [
                                    ('2001-01-01', 2),
                                    ('2002-01-01', 0),
                                    ('2003-01-01', 0),
                                ],
                                'percentage': [
                                    ('2001-01-01', 33.33),
                                    ('2002-01-01', 0.00),
                                    ('2003-01-01', 0.00),
                                ],
                            },
                        ),
                        (
                            'The other one',
                            {
                                'frequency': [
                                    ('2001-01-01', 0),
                                    ('2002-01-01', 2),
                                    ('2003-01-01', 0),
                                ],
                                'percentage': [
                                    ('2001-01-01', 0.00),
                                    ('2002-01-01', 33.33),
                                    ('2003-01-01', 0.00),
                                ],
                            },
                        ),
                        (
                            'That one',
                            {
                                'frequency': [
                                    ('2001-01-01', 0),
                                    ('2002-01-01', 0),
                                    ('2003-01-01', 1),
                                ],
                                'percentage': [
                                    ('2001-01-01', 0.00),
                                    ('2002-01-01', 0.00),
                                    ('2003-01-01', 16.67),
                                ],
                            },
                        ),
                    ],
                },
            ),
            (
                "<FormGPSField name='location' type='geopoint'>",
                'location',
                {
                    'not_provided': 1,
                    'provided': 5,
                    'show_graph': False,
                    'total_count': 6,
                },
            ),
            (
                "<NumField name='howmany' type='integer'>",
                'howmany',
                {
                    'not_provided': 1,
                    'provided': 5,
                    'show_graph': False,
                    'total_count': 6,
                    'values': (
                        (
                            '2001-01-01',
                            {
                                'mean': 1.5,
                                'median': 1.5,
                                'mode': '*',
                                'stdev': 0.7071067811865476,
                            },
                        ),
                        (
                            '2003-01-01',
                            {
                                'mean': 1.0,
                                'median': 1,
                                'mode': '*',
                                'stdev': '*',
                            },
                        ),
                        (
                            '2002-01-01',
                            {
                                'mean': 2.0,
                                'median': 2.0,
                                'mode': 2,
                                'stdev': 0.0,
                            },
                        ),
                    ),
                },
            ),
        ]

        for i, stat in enumerate(stats):
            assert stat == expected[i]

    def test_disaggregate_extended_fields(self):

        title, schemas, submissions = build_fixture(
            'auto_report_extended_fields'
        )
        fp = FormPack(schemas, title)

        report = fp.autoreport()
        stats = report.get_stats(submissions, split_by='when')

        assert stats.submissions_count == 22

        stats = [
            (str(repr(field)), field_name, stats_dict)
            for field, field_name, stats_dict in stats
        ]

        for stat in stats:
            stats_dict = dict(stat[2])
            for value in stats_dict.get('values'):
                value_list = value[1]
                percentage_responses = [
                    x[0] for x in value_list.get('percentage')
                ]
                frequency_responses = [
                    x[0] for x in value_list.get('frequency')
                ]
                assert percentage_responses == frequency_responses
                assert percentage_responses[-1] == '...'

    def test_stats_with_non_numeric_value_for_numeric_field(self):
        """
        A string response to an integer question, for example, should not cause
        a crash; it should be treated as if no response was provided
        """

        title = 'Just one number'
        schemas = [
            {
                'content': {
                    'survey': [
                        {
                            'type': 'integer',
                            'name': 'the_number',
                            'label': 'Enter the number!',
                        }
                    ]
                }
            }
        ]
        submissions = [
            {'the_number': 10},
            {'the_number': 20},
            {'the_number': 30},
            {'the_number': 'oops!'},
        ]
        fp = FormPack(schemas, title)

        report = fp.autoreport()
        stats = report.get_stats(submissions)

        assert stats.submissions_count == len(submissions)

        stats = [(str(repr(f)), n, d) for f, n, d in stats]
        expected = [
            (
                "<NumField name='the_number' type='integer'>",
                'the_number',
                {
                    'mean': 20.0,
                    'median': 20,
                    'mode': '*',
                    'not_provided': 1,
                    'provided': 3,
                    'show_graph': False,
                    'stdev': 10.0,
                    'total_count': 4,
                },
            )
        ]
        for i, stat in enumerate(stats):
            assert stat == expected[i]

    def test_stats_with_non_finite_float_value(self):
        """
        Non-finite float values (Inf, -Inf, nan) for a decimal field should
        be treated as if no response was provided (not_provided).
        """
        title = 'Just one decimal'
        schemas = [
            {
                'content': {
                    'survey': [
                        {
                            'type': 'decimal',
                            'name': 'the_number',
                            'label': 'Enter the number!',
                        }
                    ]
                }
            }
        ]
        submissions = [
            {'the_number': '1.0'},
            {'the_number': '2.0'},
            {'the_number': '3.0'},
            {'the_number': 'Inf'},
            {'the_number': '-Inf'},
            {'the_number': 'nan'},
        ]
        fp = FormPack(schemas, title)

        report = fp.autoreport()
        stats = report.get_stats(submissions)

        assert stats.submissions_count == len(submissions)

        stats = [(str(repr(f)), n, d) for f, n, d in stats]
        expected = [
            (
                "<NumField name='the_number' type='decimal'>",
                'the_number',
                {
                    'mean': 2.0,
                    'median': 2.0,
                    'mode': '*',
                    'not_provided': 3,
                    'provided': 3,
                    'show_graph': False,
                    'stdev': 1.0,
                    'total_count': 6,
                },
            )
        ]
        for i, stat in enumerate(stats):
            assert stat == expected[i]

    def test_disaggregate_with_invalid_values_for_numeric_fields(self):
        """
        Disaggregating should treat an invalid response to a numeric question
        as if no response was provided, the same way the plain report does
        """

        title = 'Numbers by site'
        schemas = [
            {
                'content': {
                    'survey': [
                        {
                            'type': 'select_one',
                            'select_from_list_name': 'sites',
                            'name': 'site',
                            'label': 'Site',
                        },
                        {
                            'type': 'integer',
                            'name': 'the_integer',
                            'label': 'Enter an integer!',
                        },
                        {
                            'type': 'decimal',
                            'name': 'the_decimal',
                            'label': 'Enter a decimal!',
                        },
                    ],
                    'choices': [
                        {'list_name': 'sites', 'name': 'north', 'label': 'N'},
                        {'list_name': 'sites', 'name': 'south', 'label': 'S'},
                    ],
                }
            }
        ]
        valid_submissions = [
            {'site': 'north', 'the_integer': '10', 'the_decimal': '1.5'},
            {'site': 'north', 'the_integer': '20', 'the_decimal': '2.5'},
            {'site': 'south', 'the_integer': '30', 'the_decimal': '3.5'},
        ]
        invalid_submissions = [
            {'site': 'north', 'the_integer': 'oops!', 'the_decimal': 'nan'},
            {'site': 'south', 'the_integer': '1 2', 'the_decimal': 'Inf'},
            {'site': 'south', 'the_integer': 'None', 'the_decimal': '-Inf'},
        ]
        blank_submissions = [
            {'site': submission['site']} for submission in invalid_submissions
        ]

        def get_stats(submissions):
            report = FormPack(schemas, title).autoreport()
            stats = report.get_stats(submissions, split_by='site')
            assert stats.submissions_count == len(submissions)
            return {name: stat for _, name, stat in stats}

        stats = get_stats(valid_submissions + invalid_submissions)

        assert stats == get_stats(valid_submissions + blank_submissions)
        assert stats['the_integer']['provided'] == 3
        assert stats['the_decimal']['provided'] == 3
        integer_values = dict(stats['the_integer']['values'])
        assert integer_values['north']['mean'] == 15
        assert integer_values['south']['mean'] == 30
        decimal_values = dict(stats['the_decimal']['values'])
        assert decimal_values['north']['mean'] == 2.0
        assert decimal_values['south']['mean'] == 3.5
