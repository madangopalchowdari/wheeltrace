import pytest
from support import LINUX, MAC

from wheeltrace.domain.models import LockPolicy, Mode, YankPolicy
from wheeltrace.formats.manifests import EXAMPLE, Manifest, parse_manifest
from wheeltrace.formats.strict import EvidenceError

HEAD = 'schema = 1\nproject = "demo"\nversion = "1.0"\n'
PROMISE = f'expected = ["{MAC}"]\n'


def parse(text: str, tags: bytes = b"") -> Manifest:
    return parse_manifest(text.encode(), lambda _: tags)


def test_the_example_is_valid_and_matches_the_specification() -> None:
    manifest = parse(EXAMPLE)
    assert manifest.requirements.files == (MAC, LINUX)
    assert manifest.deadline_s == 300
    assert manifest.lock is LockPolicy.SCOPED


def test_defaults_and_every_policy_option() -> None:
    assert parse(HEAD + PROMISE) == Manifest(
        parse(EXAMPLE).subject, parse(HEAD + PROMISE).requirements
    )
    manifest = parse(
        HEAD + PROMISE + 'deadline_s = 0\n[policy]\nyanked="allow"\nlock="all"\nverify_content=true'
    )
    policy = manifest.policy(Mode.CONSUMER)
    assert (policy.deadline_s, policy.yanked, policy.lock, policy.verify_content, policy.mode) == (
        0,
        YankPolicy.ALLOW,
        LockPolicy.ALL,
        True,
        Mode.CONSUMER,
    )


@pytest.mark.parametrize(
    ("text", "code", "path"),
    [
        ("schema = ", "not_toml", "$"),
        ("project = 1", "missing_field", "manifest.schema"),
        (HEAD.replace("1\n", "2\n", 1) + PROMISE, "out_of_range", "manifest.schema"),
        (HEAD, "nothing_promised", "manifest.expected"),
        (HEAD + "expected = []", "nothing_promised", "manifest.expected"),
        (HEAD + PROMISE + "deadline = 3", "unknown_field", "manifest.deadline"),
        (HEAD + PROMISE + "deadline_s = 1.5", "not_an_integer", "manifest.deadline_s"),
        (HEAD + PROMISE + "deadline_s = true", "not_an_integer", "manifest.deadline_s"),
        (HEAD + 'expected = ["dist/x.whl"]', "invalid_text", "manifest.expected[0]"),
        (HEAD + 'expected = ["demo-2.0.tar.gz"]', "identity_conflict", "manifest.expected[0]"),
        (HEAD + 'expected = ["demo-1.0-py3.whl"]', "malformed_filename", "manifest.expected[0]"),
        (HEAD + PROMISE + '[policy]\nlock = "some"', "unsupported_value", "manifest.policy.lock"),
        (HEAD + PROMISE + "[policy]\nx = 1", "unknown_field", "manifest.policy.x"),
        (HEAD.replace('"1.0"', '"one"') + PROMISE, "invalid_text", "manifest.version"),
        (HEAD.replace('"demo"', '"de mo"') + PROMISE, "invalid_text", "manifest.project"),
    ],
)
def test_problems_name_the_field(text: str, code: str, path: str) -> None:
    with pytest.raises(EvidenceError) as caught:
        parse(text)
    assert (caught.value.code, caught.value.path) == (code, path)


def test_not_utf8_and_too_large() -> None:
    with pytest.raises(EvidenceError, match="not_utf8"):
        parse_manifest(b"\xff", lambda _: b"")
    with pytest.raises(EvidenceError, match="too_large"):
        parse_manifest(b" " * (4 * 1024 * 1024 + 1), lambda _: b"")


def test_messages_include_a_corrective_example() -> None:
    with pytest.raises(EvidenceError, match=r'for example "demo-1\.0-py3-none-any\.whl"'):
        parse(HEAD + "expected = [1]")
    with pytest.raises(EvidenceError, match="see line 4"):
        parse(HEAD + "expected = [}")


# --- Targets -------------------------------------------------------------------------------


def target(body: str) -> str:
    return HEAD + f'[[targets]]\nid = "t"\npython = "3.13"\n{body}\n'


def test_every_way_to_declare_tags() -> None:
    profile = parse(target('platform = "win_amd64"')).requirements.targets[0]
    assert profile.tags[0] == "cp313-cp313-win_amd64"
    threaded = parse(target('platform = "win_amd64"\nfree_threaded = true')).requirements.targets[0]
    assert threaded.tags[0] == "cp313-cp313t-win_amd64"
    explicit = parse(target('tags = ["cp313-cp313-win_amd64"]')).requirements.targets[0]
    assert explicit.tags == ("cp313-cp313-win_amd64",)
    recorded = parse(target('tags_file = "tags/win.txt"'), b"py3-none-any\npy3-none-any\n")
    assert recorded.requirements.targets[0].tags == ("py3-none-any",)


@pytest.mark.parametrize("body", ["", 'platform = "plan9"', "tags = []"])
def test_a_target_without_usable_tags_is_kept_as_incomplete(body: str) -> None:
    assert parse(target(body)).requirements.targets[0].tags == ()


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ('platform = "win_amd64"\ntags = []', "ambiguous_target"),
        ("free_threaded = true", "ambiguous_target"),
        ("platform = 1", "invalid_text"),
        ('tags = ["nope"]', "invalid_text"),
        ('tags_file = "/etc/passwd"', "unsafe_path"),
        ('tags_file = "../tags"', "unsafe_path"),
        ('tags_file = "C:\\\\tags"', "unsafe_path"),
        ('tags_file = "a\\\\..\\\\..\\\\b"', "unsafe_path"),
        ('tags_file = " "', "unsafe_path"),
        ("tags_file = 1", "unsafe_path"),
    ],
)
def test_invalid_targets(body: str, code: str) -> None:
    with pytest.raises(EvidenceError) as caught:
        parse(target(body))
    assert caught.value.code == code


def test_invalid_tags_file_contents() -> None:
    for data, code in ((b"\xff", "invalid_text"), (b"nope", "invalid_text"),
                       (b"a-b-c " * 20_001, "too_many_items")):  # fmt: skip
        with pytest.raises(EvidenceError, match=code):
            parse(target('tags_file = "t"'), data)


def test_duplicate_target_ids() -> None:
    entry = '[[targets]]\nid = "t"\npython = "3.13"\n'
    with pytest.raises(EvidenceError, match="duplicate_item"):
        parse(HEAD + entry + entry)
