"""Tests for the data-quality validator."""
from family_tree.gedcom_parser import Individual, Family
from family_tree.validator import run_checks, MAX_LIFESPAN, MAX_PARENT_AGE


def _ind(id_: str, birth_year=None, death_year=None, is_deceased=False, full_name='Test Person') -> Individual:
    ind             = Individual(id=id_)
    ind.full_name   = full_name
    ind.birth_year  = birth_year
    ind.death_year  = death_year
    ind.is_deceased = is_deceased
    return ind


def _fam(id_: str, husb=None, wife=None, children=None, marr_date='', is_divorced=False) -> Family:
    fam             = Family(id=id_)
    fam.husband_id  = husb
    fam.wife_id     = wife
    fam.child_ids   = children or []
    fam.marr_date   = marr_date
    fam.is_divorced = is_divorced
    return fam


# ---------------------------------------------------------------------------
# Individual-level checks
# ---------------------------------------------------------------------------
class TestIndividualChecks:
    def test_death_before_birth_is_error(self):
        inds = {'@I1@': _ind('@I1@', birth_year=1950, death_year=1940, is_deceased=True)}
        issues = run_checks(inds, {})
        kinds = [i.kind for i in issues]
        assert 'Death before birth' in kinds
        assert any(i.severity == 'error' for i in issues)

    def test_excessive_lifespan_is_warning(self):
        inds = {'@I1@': _ind('@I1@', birth_year=1800, death_year=1800 + MAX_LIFESPAN + 1, is_deceased=True)}
        issues = run_checks(inds, {})
        assert any(i.kind == 'Excessive lifespan' and i.severity == 'warning' for i in issues)

    def test_normal_lifespan_no_issue(self):
        inds = {'@I1@': _ind('@I1@', birth_year=1900, death_year=1970, is_deceased=True)}
        issues = run_checks(inds, {})
        assert not any(i.kind in ('Death before birth', 'Excessive lifespan') for i in issues)

    def test_missing_birth_or_death_skips_lifespan_check(self):
        inds = {
            '@I1@': _ind('@I1@', birth_year=1900, death_year=None),
            '@I2@': _ind('@I2@', birth_year=None, death_year=1970, is_deceased=True),
        }
        issues = run_checks(inds, {})
        assert not issues


# ---------------------------------------------------------------------------
# Family-level checks
# ---------------------------------------------------------------------------
class TestFamilyChecks:
    def test_early_marriage_warning(self):
        inds = {'@I1@': _ind('@I1@', birth_year=1980)}
        fams = {'@F1@': _fam('@F1@', husb='@I1@', marr_date='1994')}   # age 14
        issues = run_checks(inds, fams)
        assert any(i.kind == 'Early marriage' for i in issues)

    def test_early_marriage_under_12_is_error(self):
        inds = {'@I1@': _ind('@I1@', birth_year=1980)}
        fams = {'@F1@': _fam('@F1@', husb='@I1@', marr_date='1991')}   # age 11
        issues = run_checks(inds, fams)
        assert any(i.kind == 'Early marriage' and i.severity == 'error' for i in issues)

    def test_married_after_death_is_error(self):
        inds = {'@I1@': _ind('@I1@', birth_year=1900, death_year=1950, is_deceased=True)}
        fams = {'@F1@': _fam('@F1@', husb='@I1@', marr_date='1960')}
        issues = run_checks(inds, fams)
        assert any(i.kind == 'Married after death' and i.severity == 'error' for i in issues)

    def test_parent_too_young_is_error(self):
        inds = {
            '@I1@': _ind('@I1@', birth_year=1980, full_name='Parent'),
            '@I2@': _ind('@I2@', birth_year=1990, full_name='Child'),
        }
        fams = {'@F1@': _fam('@F1@', husb='@I1@', children=['@I2@'])}
        issues = run_checks(inds, fams)
        assert any(i.kind == 'Parent too young' and i.severity == 'error' for i in issues)

    def test_parent_too_old_is_warning(self):
        inds = {
            '@I1@': _ind('@I1@', birth_year=1900, full_name='OldParent'),
            '@I2@': _ind('@I2@', birth_year=1900 + MAX_PARENT_AGE + 1, full_name='Child'),
        }
        fams = {'@F1@': _fam('@F1@', husb='@I1@', children=['@I2@'])}
        issues = run_checks(inds, fams)
        assert any(i.kind == 'Parent too old' and i.severity == 'warning' for i in issues)

    def test_normal_family_no_issues(self):
        inds = {
            '@I1@': _ind('@I1@', birth_year=1950, full_name='Father'),
            '@I2@': _ind('@I2@', birth_year=1955, full_name='Mother'),
            '@I3@': _ind('@I3@', birth_year=1980, full_name='Child'),
        }
        fams = {'@F1@': _fam('@F1@', husb='@I1@', wife='@I2@', children=['@I3@'], marr_date='1979')}
        issues = run_checks(inds, fams)
        assert not issues

    def test_no_duplicate_issues_for_same_person(self):
        """Parent-too-old triggered from both husband and wife loops must be deduped."""
        inds = {
            '@I1@': _ind('@I1@', birth_year=1900, full_name='OldParent'),
            '@I2@': _ind('@I2@', birth_year=1955, full_name='Spouse'),
            '@I3@': _ind('@I3@', birth_year=1900 + MAX_PARENT_AGE + 1, full_name='Child'),
        }
        fams = {'@F1@': _fam('@F1@', husb='@I1@', wife='@I2@', children=['@I3@'])}
        issues = run_checks(inds, fams)
        old_parent_issues = [i for i in issues if i.kind == 'Parent too old' and i.node_id == '@I1@']
        assert len(old_parent_issues) == 1

    def test_issues_sorted_errors_first(self):
        inds = {
            '@I1@': _ind('@I1@', birth_year=1950, death_year=1940, is_deceased=True),  # error
            '@I2@': _ind('@I2@', birth_year=1800, death_year=1800 + MAX_LIFESPAN + 1, is_deceased=True),  # warning
        }
        issues = run_checks(inds, {})
        severities = [i.severity for i in issues]
        error_idx   = next(j for j, s in enumerate(severities) if s == 'error')
        warning_idx = next(j for j, s in enumerate(severities) if s == 'warning')
        assert error_idx < warning_idx


# ---------------------------------------------------------------------------
# Integration: minimal_data fixture
# ---------------------------------------------------------------------------
def test_no_issues_for_clean_data(minimal_data):
    individuals, families = minimal_data
    issues = run_checks(individuals, families)
    assert issues == []
