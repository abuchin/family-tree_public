"""Names in two scripts: transliteration, the names file, the GEDCOM's own Russian names, the CLI."""
import json

import pytest

from family_tree import cli
from family_tree.gedcom_parser import UNKNOWN, Individual
from family_tree.names import (NameBook, fold, has_cyrillic, is_unsure, to_latin, to_russian,
                               tokens_to_review, write_auto)
from tests.conftest import SAMPLE_GED, _parse_string


def person(given='', surname='', maiden='', id='@I1@'):
    full = ' '.join(p for p in (given, surname) if p) or UNKNOWN
    return Individual(id=id, given_name=given or UNKNOWN, surname=surname, full_name=full, maiden_name=maiden)


# ── transliteration ──────────────────────────────────────────────────────

@pytest.mark.parametrize('latin, russian', [
    ('Jakub', 'Якуб'), ('Kowal', 'Ковал'), ('Rivka', 'Ривка'), ('Berg', 'Берг'), ('Nora', 'Нора'),
    ('Szymon', 'Шимон'), ('Wojtek', 'Войтек'), ('Edward', 'Эдвард'), ('Zhukov', 'Жуков'),
    ('Mary-Ann', 'Мари-Анн'), ("O'Brien", "О'Бриен"), ('MORRIS', 'МОРРИС'), ('Łukasz', 'Лукаш'),
])
def test_latin_to_russian_is_a_readable_draft(latin, russian):
    assert to_russian(latin) == russian


@pytest.mark.parametrize('russian, latin', [
    ('Иван Петров', 'Ivan Petrov'), ('Щукин', 'Shchukin'), ('Юлия', 'Yuliya'), ('Ёлкин', 'Yolkin'),
    ('Мария-Анна', 'Mariya-Anna'), ('Объедков', 'Obedkov'),
])
def test_russian_to_latin(russian, latin):
    assert to_latin(russian) == latin


def test_text_already_in_the_target_script_is_left_alone():
    assert to_russian('Иван Smith') == 'Иван Смит'
    assert to_latin('Ivan Петров') == 'Ivan Petrov'
    assert to_russian('') == '' and to_latin('') == ''
    assert to_russian('1880 – 1951') == '1880 – 1951'                 # digits and punctuation survive


def test_has_cyrillic_and_fold():
    assert has_cyrillic('Ёлка') and not has_cyrillic('Elka') and not has_cyrillic('')
    assert fold('Ёлкин') == fold('елкин') and fold('KOWAL') == 'kowal' and fold('Łukasz') != ''
    assert fold('Müller') == fold('muller')


# ── resolution order ─────────────────────────────────────────────────────

def test_a_person_entry_beats_the_word_lists_and_transliteration():
    book = NameBook(people={'@I1@': {'given': 'Яков'}}, given={'Jakub': 'Якуб'}, surnames={'Kowal': 'Ковалевский'},
                    auto={'surnames': {'Kowal': 'Кавал'}})
    parts = book.parts(person('Jakub', 'Kowal'), 'ru')
    assert (parts.given, parts.surname, parts.full) == ('Яков', 'Ковалевский', 'Яков Ковалевский')
    other = book.parts(person('Jakub', 'Kowal', id='@I2@'), 'ru')
    assert other.given == 'Якуб'                                       # the word list, for everyone else


def test_word_list_beats_auto_beats_transliteration_and_matching_ignores_case():
    book = NameBook(given={'JAKUB': 'Якуб'}, auto={'given': {'Rivka': 'Ревекка'}, 'surnames': {}})
    assert book.parts(person('jakub'), 'ru').given == 'Якуб'
    assert book.parts(person('Rivka'), 'ru').given == 'Ревекка'
    assert book.parts(person('Nora'), 'ru').given == 'Нора'            # nothing listed: transliterated


def test_the_gedcoms_own_russian_name_is_used():
    ind = person('Jakub', 'Kowal')
    ind.ru_name = {'given': 'Яков', 'surname': 'Ковальский'}
    assert NameBook(given={'Jakub': 'Якуб'}).parts(ind, 'ru').full == 'Яков Ковальский'


def test_multi_word_and_hyphenated_names_are_converted_word_by_word():
    book = NameBook(given={'Mary': 'Мэри', 'Ann': 'Энн'})
    assert book.parts(person('Mary Ann'), 'ru').given == 'Мэри Энн'
    assert book.parts(person('Mary-Ann'), 'ru').given == 'Мэри-Энн'


def test_maiden_name_is_converted_with_surnames():
    book = NameBook(surnames={'Berg': 'Берг'})
    assert book.parts(person('Rivka', 'Kowal', maiden='Berg'), 'ru').maiden == 'Берг'


def test_a_nameless_person_stays_unknown_in_both_languages():
    nobody = Individual(id='@I9@', given_name=UNKNOWN, full_name=UNKNOWN)
    book = NameBook()
    assert book.full_name(nobody, 'ru') == UNKNOWN and book.full_name(nobody, 'en') == UNKNOWN


def test_english_names_come_back_exactly_as_stored():
    ind = Individual(id='@I1@', given_name='John Q.', surname='Smith', full_name='John Q. Smith')
    assert NameBook().full_name(ind, 'en') == 'John Q. Smith'


def test_a_cyrillic_name_is_romanised_in_english_unless_overridden():
    ind = Individual(id='@I1@', given_name='Иван', surname='Петров', full_name='Иван Петров')
    assert NameBook().full_name(ind, 'en') == 'Ivan Petrov'
    assert NameBook().full_name(ind, 'ru') == 'Иван Петров'
    book = NameBook(people={'@I1@': {'en': {'given': 'John'}}})
    assert book.full_name(ind, 'en') == 'John Petrov'


def test_a_name_without_slashes_is_a_given_name():
    parsed = _parse_string('0 @I1@ INDI\n1 NAME Madonna\n')[0]['@I1@']
    assert NameBook(given={'Madonna': 'Мадонна'}).full_name(parsed, 'ru') == 'Мадонна'


# ── the names file ───────────────────────────────────────────────────────

def test_load_reads_a_file_and_tolerates_none(tmp_path):
    assert NameBook.load(None).people == {}
    path = tmp_path / 'n.json'
    path.write_text(json.dumps({'given': {'Jakub': 'Якуб'}}), encoding='utf-8')
    assert NameBook.load(str(path)).parts(person('Jakub'), 'ru').given == 'Якуб'


@pytest.mark.parametrize('body, message', [
    ('{not json', 'not valid JSON'),
    ('[1, 2]', 'expected a JSON object'),
    ('{"given": [1]}', 'must be an object'),
])
def test_a_bad_names_file_is_reported_not_swallowed(tmp_path, body, message):
    path = tmp_path / 'n.json'
    path.write_text(body, encoding='utf-8')
    with pytest.raises(ValueError, match=message):
        NameBook.load(str(path))


def test_a_missing_names_file_is_an_error():
    with pytest.raises(FileNotFoundError):
        NameBook.load('/no/such/names.json')


# ── the GEDCOM's own Russian names ───────────────────────────────────────

def test_parser_reads_rusname_and_tran_records():
    inds, _ = _parse_string(
        '0 HEAD\n'
        '0 @I1@ INDI\n1 NAME Jakub /Kowal/\n1 _RUSNAME Яков /Ковальский/\n'
        '0 @I2@ INDI\n1 NAME Rivka /Berg/\n2 TRAN Ривка /Берг/\n3 LANG ru\n'
        '0 @I3@ INDI\n1 NAME Sam /Cohen/\n2 TRAN Сэм /Коэн/\n3 LANG fr\n'
        '0 @I4@ INDI\n1 NAME Eli /Kowal/\n1 _RUSMARNM Леви\n'
        '0 TRLR\n')
    assert inds['@I1@'].ru_name == {'given': 'Яков', 'surname': 'Ковальский'}
    assert inds['@I2@'].ru_name == {'given': 'Ривка', 'surname': 'Берг'}
    assert inds['@I3@'].ru_name == {}                                  # a French translation is not Russian
    assert inds['@I4@'].ru_name == {'maiden': 'Леви'}
    assert inds['@I1@'].full_name == 'Jakub Kowal'                     # the Latin name is untouched


# ── the `names` command ──────────────────────────────────────────────────

def test_tokens_to_review_lists_only_what_is_undecided():
    inds, _ = _parse_string('0 @I1@ INDI\n1 NAME Jakub /Kowal/\n0 @I2@ INDI\n1 NAME Rivka /Kowal/\n'
                            '0 @I3@ INDI\n1 NAME Иван /Петров/\n0 TRLR\n')
    todo = tokens_to_review(inds, NameBook(given={'jakub': 'Якуб'}))
    assert todo == {'given': {'Rivka': 'Ривка'}, 'surnames': {'Kowal': 'Ковал'}}   # Cyrillic needs nothing
    assert tokens_to_review(inds, NameBook(people={'@I2@': {}}, given={'Jakub': 'x'}, surnames={'Kowal': 'y'})) \
        == {'given': {}, 'surnames': {}}


def test_unsure_spellings_are_flagged():
    assert is_unsure('Matthew') and is_unsure('Wojtek') and is_unsure('Łukasz') and not is_unsure('Nora')


def test_write_auto_adds_but_never_overwrites(tmp_path):
    path = tmp_path / 'n.json'
    path.write_text(json.dumps({'given': {'Jakub': 'Яков'}, 'auto': {'surnames': {'Kowal': 'Каваль'}}}),
                    encoding='utf-8')
    added = write_auto(str(path), {'given': {'Jakub': 'Якуб', 'Nora': 'Нора'}, 'surnames': {'Kowal': 'Ковал'}})
    saved = json.loads(path.read_text(encoding='utf-8'))
    assert added == 1
    assert saved['given'] == {'Jakub': 'Яков'}                         # a person's edit survives
    assert saved['auto'] == {'given': {'Nora': 'Нора'}, 'surnames': {'Kowal': 'Каваль'}}
    assert write_auto(str(path), {'given': {'Nora': 'Нора'}}) == 0 and not (tmp_path / 'n.json.tmp').exists()


def test_write_auto_creates_the_file(tmp_path):
    path = tmp_path / 'new.json'
    assert write_auto(str(path), {'given': {'Nora': 'Нора'}, 'surnames': {}}) == 1
    assert 'Нора' in path.read_text(encoding='utf-8')                  # real Cyrillic, not \u escapes


def test_names_command_reports_then_writes(tmp_path, capsys):
    path = tmp_path / 'n.json'
    assert cli.main(['names', SAMPLE_GED, '--names', str(path)]) == 0
    out = capsys.readouterr().out
    assert 'Jakub' in out and 'Якуб' in out and 'Run again with --write' in out and not path.exists()
    assert cli.main(['names', SAMPLE_GED, '--names', str(path), '--write']) == 0
    assert 'Added' in capsys.readouterr().out and path.exists()
    assert cli.main(['names', SAMPLE_GED, '--names', str(path)]) == 0
    assert 'already covered' in capsys.readouterr().out                # a rerun proposes nothing new


def test_names_command_reports_a_bad_file_cleanly(tmp_path, capsys):
    bad = tmp_path / 'bad.json'
    bad.write_text('{oops', encoding='utf-8')
    assert cli.main(['names', SAMPLE_GED, '--names', str(bad)]) == 2
    assert 'not valid JSON' in capsys.readouterr().err


# ── regressions found in code review ─────────────────────────────────────

CYRILLIC_FILE = ('0 HEAD\n0 @I1@ INDI\n1 NAME Иван /Петров/\n1 _MARNM Сидорова\n1 SEX M\n0 TRLR\n')


def test_a_cyrillic_file_is_romanised_everywhere_in_english(tmp_path):
    """The card, search text and maiden name follow the tree label, not just the Timeline."""
    from family_tree.data import load_family
    path = tmp_path / 'c.ged'
    path.write_text(CYRILLIC_FILE, encoding='utf-8')
    d = load_family(str(path))
    node = d.person_data['@I1@']
    assert node['full_name'] == 'Ivan Petrov (née Sidorova)' and node['maiden_name'] == 'Sidorova'
    assert node['label_en'].startswith('Ivan\nPetrov') and d.names_for('en')['@I1@'] == 'Ivan Petrov'
    assert node['full_name_ru'] == 'Иван Петров (урожд. Сидорова)'     # Russian keeps what was written


def test_search_finds_a_cyrillic_file_by_latin_and_cyrillic_text(tmp_path):
    from family_tree.callbacks import _search_panel
    from family_tree.data import load_family
    path = tmp_path / 'c.ged'
    path.write_text(CYRILLIC_FILE, encoding='utf-8')
    elements = load_family(str(path)).elements
    for query in ('ivan', 'иван', 'ПЕТРОВ'):
        panel, ids = _search_panel(query, elements, 'en')
        assert ids == {'@I1@'}, query


def test_slashless_russian_name_is_split_into_given_and_surname():
    inds, _ = _parse_string('0 @I1@ INDI\n1 NAME John /Smith/\n1 _RUSNAME Джон Смит\n0 TRLR\n')
    assert inds['@I1@'].ru_name == {'given': 'Джон', 'surname': 'Смит'}
    assert NameBook().full_name(inds['@I1@'], 'ru') == 'Джон Смит'     # not "Джон Смит Смит"
    one_word, _ = _parse_string('0 @I1@ INDI\n1 NAME Madonna\n1 _RUSNAME Мадонна\n0 TRLR\n')
    assert one_word['@I1@'].ru_name == {'given': 'Мадонна', 'surname': ''}


def test_a_russian_maiden_name_does_not_block_a_later_tran_name():
    inds, _ = _parse_string('0 @I1@ INDI\n1 NAME Jane /Doe/\n1 _RUSMARNM Роу\n2 TRAN Джейн /До/\n'
                            '0 @I2@ INDI\n1 NAME Jane /Doe/\n1 _RUSMARNM Роу\n'
                            '1 NAME Jane /Doe/\n2 TRAN Джейн /До/\n3 LANG ru\n0 TRLR\n')
    assert inds['@I2@'].ru_name == {'maiden': 'Роу', 'given': 'Джейн', 'surname': 'До'}


def test_review_skips_words_the_gedcom_already_translates():
    inds, _ = _parse_string('0 @I1@ INDI\n1 NAME John /Smith/\n2 TRAN Джон /Смит/\n3 LANG ru\n'
                            '0 @I2@ INDI\n1 NAME John /Brown/\n0 TRLR\n')
    todo = tokens_to_review(inds, NameBook())
    assert 'Smith' not in todo['surnames'] and todo['surnames'] == {'Brown': 'Бровн'}
    assert todo['given'] == {'John': to_russian('John')}               # John 2 still needs one


def test_fold_keeps_short_i_distinct_from_i():
    assert fold('Майер') != fold('Маиер') and fold('Йорк') == fold('йорк')
    assert fold('Ёлка') == fold('елка') and fold('Müller') == fold('muller')


def test_more_risky_spellings_are_starred():
    for word in ('John', 'JOHN', 'Helen', 'McKay', 'Jakub'):
        assert is_unsure(word), word
    assert not is_unsure('Nora')


def test_names_write_creates_the_data_directory(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(['names', SAMPLE_GED, '--write']) == 0               # no data/ folder yet
    assert (tmp_path / 'data' / 'names_ru.json').exists()
    assert 'Added' in capsys.readouterr().out


def test_write_auto_refuses_a_broken_existing_file(tmp_path):
    path = tmp_path / 'n.json'
    path.write_text('{oops', encoding='utf-8')
    with pytest.raises(ValueError):
        write_auto(str(path), {'given': {'A': 'А'}})
    assert path.read_text(encoding='utf-8') == '{oops'                    # the user's file is untouched
