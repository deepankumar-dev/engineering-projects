import pytest

from reelfactory.grounding import capitalized_terms, check_grounding, check_image_prompt_names, term_grounded
from reelfactory.models import Job
from reelfactory.store import JobStore
from verify_helpers import make_verify_job


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("It was built in Japan by Hideyoshi.", ["Japan", "Hideyoshi"]),
        ("Napoleon built it.", []),  # sentence-initial: a documented limit of this layer
        ("He left. Then Napoleon arrived.", ["Napoleon"]),
        ('She said: "Rome fell."', []),  # after a colon counts as a sentence start
        ("It was NASA's idea.", ["NASA"]),
        ("I think so.", []),
        ("the old tea room", []),
    ],
)
def test_capitalized_terms(text, expected):
    assert capitalized_terms(text) == expected


def test_term_grounding_allows_stems_but_not_strangers():
    vocab = {"japan", "gold", "kintsugi"}
    assert term_grounded("Japanese", vocab)  # shares the 'japan' stem
    assert term_grounded("Gold", vocab)
    assert not term_grounded("Paris", vocab)
    assert not term_grounded("Gol", vocab)  # short words must match exactly


@pytest.fixture
def job(tmp_path) -> Job:
    return make_verify_job(JobStore(tmp_path))


def edited(job: Job, scene_index: int = 0, **scene_changes) -> Job:
    """Copy of `job` with one scene changed (model_copy skips validation; we only want to call checks)."""
    scenes = list(job.script.scenes)
    scenes[scene_index] = scenes[scene_index].model_copy(update=scene_changes)
    return job.model_copy(update={"script": job.script.model_copy(update={"scenes": scenes})})


def test_grounded_script_has_no_problems(job):
    assert check_grounding(job) == []


def test_invented_number_in_voiceover(job):
    problems = check_grounding(edited(job, voiceover="It began in 1900."))
    assert len(problems) == 1 and "scene:1:voiceover" in problems[0] and "1900" in problems[0]


def test_invented_name_in_voiceover(job):
    problems = check_grounding(edited(job, voiceover="It was devised by Napoleon for his court."))
    assert any("Napoleon" in p for p in problems)


def test_name_feedback_tells_the_writer_how_to_fix_title_case(job):
    # Live run: a Title Case caption ("Built Section by Section") was rejected three times in a row.
    problems = check_grounding(edited(job, voiceover="It was devised by Napoleon for his court."))
    assert any("sentence case" in p and "Napoleon" in p for p in problems)


def test_invented_claim_in_scene_caption(job):
    assert any("scene:2:caption" in p for p in check_grounding(edited(job, 1, caption="Since 1750")))


def test_invented_number_in_hook_and_post_caption(job):
    script = job.script.model_copy(update={"hook": "Invented in 1750?"})
    post = job.post.model_copy(update={"caption": "Born in Paris."})
    problems = check_grounding(job.model_copy(update={"script": script, "post": post}))
    assert any("[hook]" in p for p in problems) and any("[post_caption]" in p for p in problems)


def test_numbers_may_come_from_the_title(job):
    topic = job.topic.model_copy(update={"title": "Apollo 11"})
    j = edited(job.model_copy(update={"topic": topic}), voiceover="Apollo 11 mends pottery.")
    assert not any("number" in p for p in check_grounding(j))


def test_support_is_per_scene_not_global(job):
    # "Japanese" is in fact f2 only; scene 1 cites f1, so using it there is ungrounded
    assert any("Japanese" in p for p in check_grounding(edited(job, voiceover="It is a Japanese method.")))


def test_image_prompt_names(job):
    assert check_image_prompt_names(job, []) == []
    assert check_image_prompt_names(edited(job, image_prompt="a bowl painted by Hokusai"), [])
    assert check_image_prompt_names(edited(job, image_prompt="a bowl in the Japanese style"), []) != []
    assert (
        check_image_prompt_names(edited(job, image_prompt="a bowl in the Japanese style"), ["japanese"]) == []
    )
    # a title word starting the prompt is a name even though it is sentence-initial
    assert check_image_prompt_names(edited(job, image_prompt="Kintsugi bowl on a table"), [])


# --- image prompts: behaviour on generic words in a title like "Rosetta Stone" ---

from reelfactory.grounding import image_prompt_problem  # noqa: E402


@pytest.mark.parametrize(
    ("prompt", "ok"),
    [
        ("a carved stone slab in dim light", True),  # 'stone' is a generic word: fine in lowercase
        ("an ancient inscription in three scripts", True),
        ("a robed scholar studying a tablet", True),
        ("the rosetta stone on a velvet cushion", True),  # lowercase topic words are not names
        ("the Rosetta Stone on a velvet cushion", False),
        ("Stone slab in dim light", False),  # format violation; the writer is told how to fix it
        ("Champollion at a writing desk", False),  # a name at the START is now caught too
        ("a bowl. Soft light, Japanese style", False),  # capitals in later sentences count
        ("a bowl in the Japanese style", False),
    ],
)
def test_image_prompt_rule_table(prompt, ok):
    assert (image_prompt_problem(prompt, []) is None) is ok


def test_image_prompt_allowlist():
    assert image_prompt_problem("a bowl in the Japanese style", ["Japanese"]) is None


def test_message_tells_the_writer_how_to_fix_it():
    assert "lowercase" in image_prompt_problem("Stone slab", [])  # type: ignore[operator]


# --- fact.text no longer counts as proof of a number or name; only the evidence does ---


def test_a_name_only_in_fact_text_does_not_ground_a_voiceover(tmp_path):
    def edit(d):
        d["facts"][0]["text"] += " It was famously loved by Napoleon."  # text only; evidence lacks it
        d["script"]["scenes"][0]["voiceover"] = "Kintsugi was loved by Napoleon."

    job = make_verify_job(JobStore(tmp_path), edit)
    assert any("Napoleon" in p for p in check_grounding(job))


def test_a_number_only_in_fact_text_does_not_ground_a_voiceover(tmp_path):
    def edit(d):
        d["facts"][0]["text"] += " It began in 1900."  # text only; evidence lacks it
        d["script"]["scenes"][0]["voiceover"] = "It began in 1900."

    job = make_verify_job(JobStore(tmp_path), edit)
    assert any("1900" in p for p in check_grounding(job))


def test_a_name_in_the_evidence_still_grounds_a_voiceover(tmp_path):
    def edit(d):
        d["script"]["scenes"][1]["voiceover"] = "It is tied to the idea of wabi-sabi and Japanese aesthetics."

    assert check_grounding(make_verify_job(JobStore(tmp_path), edit)) == []


# --- hook and post caption may only use facts that some scene cites ---

UNCITED = {
    "id": "f3",
    "text": "Padding sentence seven keeps the article comfortably long.",
    "evidence": "Padding sentence number 7 keeps the article comfortably long.",
}


def with_uncited_fact(tmp_path, **script_changes):
    def edit(d):
        d["facts"].append(UNCITED)  # f3: present in the job, cited by no scene
        d["script"].update(script_changes.pop("script", {}))
        d["post"].update(script_changes.pop("post", {}))

    return make_verify_job(JobStore(tmp_path), edit)


def test_hook_may_not_use_a_number_from_an_uncited_fact(tmp_path):
    job = with_uncited_fact(tmp_path, script={"hook": "Chapter 7 of a golden story"})
    problems = check_grounding(job)
    assert any("[hook]" in p and "'7'" in p for p in problems)


def test_post_caption_may_not_use_a_number_from_an_uncited_fact(tmp_path):
    job = with_uncited_fact(tmp_path, post={"caption": "Read all 7 chapters."})
    assert any("[post_caption]" in p and "'7'" in p for p in check_grounding(job))


def test_hook_and_caption_may_use_cited_facts(tmp_path):
    job = with_uncited_fact(
        tmp_path,
        script={"hook": "A story of gold and Japanese aesthetics"},  # f1 / f2 evidence, both cited
        post={"caption": "Gold seams and wabi-sabi."},
    )
    assert check_grounding(job) == []


def test_cited_fact_ids_are_the_union_over_scenes_in_first_use_order(tmp_path):
    from reelfactory.grounding import build_units, cited_fact_ids

    job = with_uncited_fact(tmp_path)
    assert cited_fact_ids(job.script) == ("f1", "f2")
    by_id = {u.id: u for u in build_units(job)}
    assert by_id["hook"].fact_ids == ("f1", "f2") == by_id["post_caption"].fact_ids  # f3 excluded
