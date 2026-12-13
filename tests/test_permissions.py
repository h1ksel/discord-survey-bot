from types import SimpleNamespace as NS

from config import load_config
from permissions import is_admin, should_ignore_author

CFG = load_config({"DISCORD_TOKEN": "x", "ADMIN_ROLE_ID": "500", "ADMIN_USER_IDS": "7"})


def member(user_id=1, administrator=False, role_ids=()):
    return NS(
        id=user_id,
        guild_permissions=NS(administrator=administrator),
        roles=[NS(id=r) for r in role_ids],
    )


def test_administrator_permission():
    assert is_admin(member(administrator=True), CFG)


def test_admin_role():
    assert is_admin(member(role_ids=[500]), CFG)


def test_whitelisted_user_even_in_dm():
    dm_user = NS(id=7)  # plain User: no roles or permissions
    assert is_admin(dm_user, CFG)


def test_regular_member_is_denied():
    assert not is_admin(member(role_ids=[123]), CFG)
    assert not is_admin(NS(id=99), CFG)


def test_bots_are_ignored():
    assert should_ignore_author(NS(bot=True))
    assert not should_ignore_author(NS(bot=False))


def test_bot_never_pings_everyone_or_roles():
    from bot import SAFE_MENTIONS
    assert SAFE_MENTIONS.everyone is False and SAFE_MENTIONS.roles is False


def test_organizer_role_from_setup_grants_admin():
    cfg = load_config({"DISCORD_TOKEN": "x"})
    assert is_admin(member(role_ids=[900]), cfg, organizer_role_id=900)
    assert not is_admin(member(role_ids=[900]), cfg)
    assert not is_admin(member(role_ids=[1]), cfg, organizer_role_id=900)


def test_open_access_makes_everyone_admin():
    open_cfg = load_config({"DISCORD_TOKEN": "x", "OPEN_ACCESS": "1"})
    assert is_admin(member(), open_cfg) and is_admin(NS(id=99), open_cfg)
    assert not load_config({"DISCORD_TOKEN": "x"}).open_access  # off by default
