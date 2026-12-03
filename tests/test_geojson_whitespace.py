import json

from formpack import FormPack

from .fixtures import build_fixture


def test_geojson_shape_with_spaces_after_semicolons():
    title, schemas, submissions = build_fixture('all_geo_types')
    fp = FormPack(schemas, title)
    export = fp.export(versions=fp.versions.keys())
    expected = json.loads(
        ''.join(export.to_geojson(submissions, geo_question_name='Shape'))
    )
    assert len(expected['features']) == len(submissions)

    for submission in submissions:
        for name in submission:
            if name.split('/')[-1] == 'Shape':
                submission[name] = submission[name].replace(';', '; ')

    actual = json.loads(
        ''.join(export.to_geojson(submissions, geo_question_name='Shape'))
    )
    assert actual == expected
