"""/setup plan: idempotent matching, never touching foreign channels, bot permission list."""
import server_layout as sl
import texts


def test_fresh_server_creates_everything():
    plan = sl.make_plan(["@everyone"], ["Загальне"], {"загальне": ["основной"]})
    assert not any(it.exists for it in plan)
    assert [it.kind for it in plan].count("channel") == 6


def test_second_run_finds_everything_by_name():
    cats = {sl.norm(texts.SETUP_CAT_PUBLIC): [texts.SETUP_CH_SURVEYS, texts.SETUP_CH_HOW, texts.SETUP_CH_RESULTS],
            sl.norm(texts.SETUP_CAT_ORGANIZERS): [texts.SETUP_CH_ADMIN, texts.SETUP_CH_REPORTS,
                                                  texts.SETUP_CH_QUESTIONS]}
    plan = sl.make_plan([texts.SETUP_ROLE_NAME], [texts.SETUP_CAT_PUBLIC, texts.SETUP_CAT_ORGANIZERS], cats)
    assert all(it.exists for it in plan)
    assert texts.SETUP_NOTHING_TO_DO in sl.render_plan(plan)


def test_rerun_after_v1_layout_adds_only_new_channels():
    """The user already ran /setup v1: only #📣, #📊, #📥 are planned for creation."""
    cats = {sl.norm(texts.SETUP_CAT_PUBLIC): ["📢-опитування", "ℹ-як-це-працює"],
            sl.norm(texts.SETUP_CAT_ORGANIZERS): ["🛠-створення-опитувань"]}
    plan = sl.make_plan([texts.SETUP_ROLE_NAME], [texts.SETUP_CAT_PUBLIC, texts.SETUP_CAT_ORGANIZERS], cats)
    assert sorted(it.key for it in plan if not it.exists) == ["questions", "reports", "results"]


def test_name_matching_ignores_emoji_case_and_dashes():
    assert sl.norm("📢-опитування") == sl.norm("опитування") == sl.norm("Опитування")
    assert sl.norm("🔒 ОРГАНІЗАТОРИ") == "організатори"


def test_same_name_channel_outside_our_category_is_not_reused():
    """User's own #опитування in another category must stay untouched: we create our own."""
    plan = sl.make_plan([], ["Загальне"], {"загальне": ["опитування"]})
    surveys = next(it for it in plan if it.key == "surveys")
    assert not surveys.exists


def test_bot_needs_manage_channels_and_roles():
    perms = sl.needed_bot_permissions()
    assert {"manage_channels", "manage_roles", "create_private_threads"} <= perms


def test_members_cannot_chat_in_survey_channel_but_can_answer_in_threads():
    surveys = sl.LAYOUT[0].channels[0]
    everyone = surveys.overwrites["everyone"]
    assert everyone["send_messages"] is False and everyone["send_messages_in_threads"] is True
    assert sl.LAYOUT[1].overwrites["everyone"]["view_channel"] is False  # organizers' category is hidden


def test_repair_finds_missing_bot_thread_permissions():
    """A survey channel from an older /setup (or edited by hand): the bot lost thread rights."""
    spec = sl.LAYOUT[0].channels[0].overwrites
    current = {"everyone": dict(spec["everyone"]), "organizers": dict(spec["organizers"]),
               "bot": {**spec["bot"], "create_private_threads": None, "send_messages_in_threads": False}}
    assert sl.overwrite_fixes(current, spec) == {
        "bot": {"create_private_threads": True, "send_messages_in_threads": True}}


def test_repair_of_correct_channel_changes_nothing():
    spec = sl.LAYOUT[0].channels[0].overwrites
    assert sl.overwrite_fixes({who: dict(r) for who, r in spec.items()}, spec) == {}


def test_repair_of_channel_without_overwrites_sets_everything():
    spec = sl.LAYOUT[1].overwrites
    assert sl.overwrite_fixes({}, spec) == spec


def test_survey_channel_lets_bot_run_private_threads():
    bot = sl.LAYOUT[0].channels[0].overwrites["bot"]
    for perm in ("view_channel", "send_messages", "create_private_threads", "send_messages_in_threads"):
        assert bot[perm] is True


def test_welcome_lists_commands_and_participation_words():
    text = texts.SETUP_WELCOME.format(surveys="#опитування")
    for must in ("/participate", "/survey", "/summary", "/export", "/close", "/setup", "/ping",
                 "«пропустити»", "«стоп»", "«назад»", "#опитування"):
        assert must in text
    assert len(text) < 2000 - len(texts.SETUP_WELCOME_ORGANIZERS)  # one Discord message


def test_bot_can_read_pins_in_read_only_channels():
    how = sl.LAYOUT[0].channels[1].overwrites["bot"]
    assert how["read_message_history"] is True
