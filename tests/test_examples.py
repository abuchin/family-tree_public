"""The top-level ``examples/`` folder: visible copies of the sample that ``family-tree demo`` uses."""
import filecmp
import os

import pytest

from family_tree.app import create_app

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
EXAMPLES = os.path.join(ROOT, 'examples')
PACKAGED = os.path.join(ROOT, 'family_tree', 'sample')
FILES = ('sample_family.ged', 'sample_places.json', 'sample_names_ru.json')


@pytest.mark.parametrize('name', FILES)
def test_examples_match_the_packaged_sample(name):
    """Two copies must not drift: the demo uses one, readers look at the other."""
    assert filecmp.cmp(os.path.join(EXAMPLES, name), os.path.join(PACKAGED, name), shallow=False)


def test_the_documented_command_works():
    """``family-tree serve examples/sample_family.ged --places ... --names ...`` loads the whole family."""
    app = create_app(os.path.join(EXAMPLES, 'sample_family.ged'),
                     places_file=os.path.join(EXAMPLES, 'sample_places.json'),
                     names=os.path.join(EXAMPLES, 'sample_names_ru.json'), password='')
    data = app.family_data
    assert (data.total_people, data.total_families) == (25, 8)
    assert 'Якуб Ковал' in data.names_for('ru').values()          # the names file is applied
    assert any(i.severity for i in data.issues)                    # the deliberate demo error is there
