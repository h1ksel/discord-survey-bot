"""/setup plan: idempotent matching, never touching foreign channels, bot permission list."""
import server_layout as sl
import texts


def test_fresh_server_creates_everything():
    plan = sl.make_plan(["@everyone"], ["Загальне"], {"загальне": ["основной"]})
    assert not any(it.exists for it in plan)
    assert [it.kind for it in plan].count("channel") == 3


def test_second_run_finds_everything_by_name():
    cats = {sl.norm(texts.SETUP_CAT_PUBLIC): [texts.SETUP_CH_SURVEYS, texts.SETUP_CH_HOW],
            sl.norm(texts.SETUP_CAT_ORGANIZERS): [texts.SETUP_CH_ADMIN]}
    plan = sl.make_plan([texts.SETUP_ROLE_NAME], [texts.SETUP_CAT_PUBLIC, texts.SETUP_CAT_ORGANIZERS], cats)
    assert all(it.exists for it in plan)
    assert texts.SETUP_NOTHING_TO_DO in sl.render_plan(plan)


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
