"""Tests for gedcom_parser: date extraction, name parsing, and full parse."""
from family_tree.gedcom_parser import _extract_year, _parse_name
from tests.conftest import _parse_string, MINIMAL_GEDCOM


# ---------------------------------------------------------------------------
# _extract_year
# ---------------------------------------------------------------------------
class TestExtractYear:
    def test_plain_year(self):
        assert _extract_year('1 JAN 1950') == 1950

    def test_qualifier_abt(self):
        assert _extract_year('ABT 1875') == 1875

    def test_qualifier_bef(self):
        assert _extract_year('BEF 1 JAN 1900') == 1900

    def test_qualifier_aft(self):
        assert _extract_year('AFT 1920') == 1920

    def test_between_range_takes_first_year(self):
        assert _extract_year('BET 1800 AND 1810') == 1800

    def test_empty_string(self):
        assert _extract_year('') is None

    def test_none_input(self):
        assert _extract_year(None) is None  # type: ignore[arg-type]

    def test_no_year_in_string(self):
        assert _extract_year('Unknown') is None

    def test_four_digit_year_only(self):
        assert _extract_year('1985') == 1985


# ---------------------------------------------------------------------------
# _parse_name
# ---------------------------------------------------------------------------
class TestParseName:
    def test_standard_slash_surname(self):
        given, surname, full = _parse_name('John /Smith/')
        assert given   == 'John'
        assert surname == 'Smith'
        assert full    == 'John Smith'

    def test_no_surname_delimiters(self):
        given, surname, full = _parse_name('SingleName')
        assert given   == 'SingleName'
        assert surname == ''
        assert full    == 'SingleName'

    def test_empty_surname_between_slashes(self):
        given, surname, full = _parse_name('John //')
        assert surname == ''
        assert given   == 'John'

    def test_empty_string(self):
        given, surname, full = _parse_name('')
        assert given   == 'Unknown'
        assert surname == ''
        assert full    == 'Unknown'

    def test_only_slashes(self):
        given, surname, full = _parse_name('/')
        assert given == 'Unknown'

    def test_suffix_after_surname(self):
        # "John /Smith/ Jr" → given="John Jr", surname="Smith"
        given, surname, full = _parse_name('John /Smith/ Jr')
        assert surname == 'Smith'
        assert 'John' in given
        assert 'Jr'   in given

    def test_full_name_combines_given_and_surname(self):
        _, _, full = _parse_name('Mary /Jones/')
        assert full == 'Mary Jones'


# ---------------------------------------------------------------------------
# parse_gedcom — full round-trip
# ---------------------------------------------------------------------------
class TestParseGedcom:
    def test_individual_count(self, minimal_data):
        individuals, _ = minimal_data
        assert len(individuals) == 4

    def test_family_count(self, minimal_data):
        _, families = minimal_data
        assert len(families) == 1

    def test_individual_fields(self, minimal_data):
        individuals, _ = minimal_data
        john = individuals['@I1@']
        assert john.given_name  == 'John'
        assert john.surname     == 'Smith'
        assert john.full_name   == 'John Smith'
        assert john.sex         == 'M'
        assert john.birth_year  == 1950
        assert john.death_year  == 2020
        assert john.is_deceased is True
        assert john.death_place == 'London, England'

    def test_living_individual_not_deceased(self, minimal_data):
        individuals, _ = minimal_data
        jane = individuals['@I2@']
        assert jane.is_deceased is False
        assert jane.birth_year  == 1955

    def test_family_links(self, minimal_data):
        individuals, families = minimal_data
        fam = families['@F1@']
        assert fam.husband_id == '@I1@'
        assert fam.wife_id    == '@I2@'
        assert '@I3@' in fam.child_ids
        assert '@I4@' in fam.child_ids

    def test_marriage_date_and_place(self, minimal_data):
        _, families = minimal_data
        fam = families['@F1@']
        assert '1979' in fam.marr_date
        assert 'New York' in fam.marr_place

    def test_divorced_family(self, divorced_data):
        _, families = divorced_data
        fam = families['@F10@']
        assert fam.is_divorced is True

    def test_not_divorced_by_default(self, minimal_data):
        _, families = minimal_data
        fam = families['@F1@']
        assert fam.is_divorced is False

    def test_bom_stripped(self, tmp_path):
        """Parser must strip a UTF-8 BOM silently."""
        ged = tmp_path / 'bom.ged'
        ged.write_bytes(b'\xef\xbb\xbf' + MINIMAL_GEDCOM.encode('utf-8'))
        from family_tree.gedcom_parser import parse_gedcom
        individuals, _ = parse_gedcom(str(ged))
        assert len(individuals) == 4

    def test_givn_tag_fixes_unknown_given_name(self):
        """GIVN sub-tag of NAME should overwrite 'Unknown' given_name."""
        gedcom = """\
0 HEAD
0 @I99@ INDI
1 NAME //
2 GIVN RealGivenName
2 SURN RealSurname
0 TRLR
"""
        individuals, _ = _parse_string(gedcom)
        ind = individuals['@I99@']
        assert ind.given_name == 'RealGivenName'
        assert ind.surname    == 'RealSurname'

    def test_surn_tag_does_not_overwrite_existing_surname(self):
        """SURN sub-tag must not overwrite a surname already set from NAME."""
        gedcom = """\
0 HEAD
0 @I98@ INDI
1 NAME John /CorrectSurname/
2 GIVN John
2 SURN DifferentSurname
0 TRLR
"""
        individuals, _ = _parse_string(gedcom)
        ind = individuals['@I98@']
        assert ind.surname == 'CorrectSurname'
