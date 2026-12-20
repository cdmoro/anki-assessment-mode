"""Classify display labels without changing answer keys or grading."""

from unicodedata import normalize


# Exact, complete pairs only. Each tuple is (affirmative, negative).
TRUE_FALSE = (
    ('true', 'false'),
    ('verdadero', 'falso'), ('cierto', 'falso'),
    ('verdadeiro', 'falso'),
    ('vrai', 'faux'),
    ('vero', 'falso'),
    ('wahr', 'falsch'), ('richtig', 'falsch'),
    ('waar', 'onwaar'), ('juist', 'onjuist'),
    ('cert', 'fals'),
    ('prawda', 'fałsz'),
    ('sant', 'falskt'), ('sandt', 'falsk'), ('sant', 'usant'),
    ('oikein', 'väärin'),
    ('doğru', 'yanlış'),
    ('истина', 'ложь'), ('верно', 'неверно'),
    ('правда', 'неправда'),
    ('σωστό', 'λάθος'),
    ('נכון', 'לא נכון'),
    ('صح', 'خطأ'), ('صحيح', 'خطأ'),
    ('正しい', '間違い'), ('正', '誤'), ('○', '×'),
    ('참', '거짓'),
    ('正确', '错误'), ('正確', '錯誤'), ('对', '错'), ('對', '錯'),
)

YES_NO = (
    ('yes', 'no'),
    ('sí', 'no'), ('si', 'no'),
    ('sim', 'não'), ('sim', 'nao'),
    ('oui', 'non'),
    ('sì', 'no'),
    ('ja', 'nein'), ('ja', 'nee'), ('ja', 'nej'), ('ja', 'nei'),
    ('tak', 'nie'), ('kyllä', 'ei'),
    ('evet', 'hayır'),
    ('да', 'нет'), ('так', 'ні'),
    ('ναι', 'όχι'),
    ('כן', 'לא'), ('نعم', 'لا'),
    ('はい', 'いいえ'), ('예', '아니요'), ('네', '아니요'),
    ('是', '否'),
)


def normalized_label(label):
    return ' '.join(normalize('NFKC', label).casefold().split())


def boolean_options(labels):
    """Return the instruction and symbols in displayed order for a known pair.

    Symbols indicate affirmative/negative, not the correct answer.
    """
    if len(labels) != 2:
        return None
    pair = tuple(normalized_label(label) for label in labels)
    for instruction, pairs in (('True or false', TRUE_FALSE), ('Yes or no', YES_NO)):
        if pair in pairs:
            return instruction, ('✓', '×')
        if pair[::-1] in pairs:
            return instruction, ('×', '✓')
    return None
