"""Handler wiring.  Order matters: conversations first, then callbacks."""

from __future__ import annotations

from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    filters,
)

from . import admin, browse, common, leadflow, leads_admin, owner, search
from .. import wizard


def _calc_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(common.calc_start, pattern=r"^calc:(deposit|rent)$")
        ],
        states={
            common.CALC_STATE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, common.calc_input)
            ]
        },
        fallbacks=[
            CommandHandler("cancel", common.calc_cancel),
            CallbackQueryHandler(common.calc_cancel, pattern=r"^menu:home$"),
        ],
        allow_reentry=True,
        name="calculator",
    )


def register(app: Application) -> None:
    # -- conversations ---------------------------------------------------- #
    app.add_handler(wizard.build_conversation())
    app.add_handler(leadflow.build_conversation())
    app.add_handler(search.build_conversation())
    app.add_handler(leads_admin.build_conversation())
    app.add_handler(owner.build_add_admin_conversation())
    app.add_handler(owner.build_broadcast_conversation())
    app.add_handler(owner.build_settings_conversation())
    app.add_handler(_calc_conversation())

    # -- commands --------------------------------------------------------- #
    app.add_handler(CommandHandler("start", common.start))
    app.add_handler(CommandHandler("help", common.help_command))
    app.add_handler(CommandHandler("cancel", common.cancel_command))
    app.add_handler(CommandHandler("id", common.my_id))
    app.add_handler(CommandHandler("search", search.search_command))
    app.add_handler(CommandHandler("favorites", browse.favorites_command))
    app.add_handler(CommandHandler("admin", admin.panel))
    app.add_handler(CommandHandler("stats", admin.stats_panel))
    app.add_handler(CommandHandler("leads", leads_admin.leads_menu))
    app.add_handler(CommandHandler("owner", owner.panel))

    # -- generic menu ----------------------------------------------------- #
    app.add_handler(CallbackQueryHandler(common.menu_home, pattern=r"^menu:home$"))
    app.add_handler(CallbackQueryHandler(common.menu_about, pattern=r"^menu:about$"))
    app.add_handler(CallbackQueryHandler(common.menu_my, pattern=r"^menu:my$"))
    app.add_handler(CallbackQueryHandler(common.calc_menu, pattern=r"^menu:calc$"))
    app.add_handler(CallbackQueryHandler(common.noop, pattern=r"^noop$"))
    app.add_handler(CallbackQueryHandler(common.share_property, pattern=r"^share:\d+$"))

    # -- browse ----------------------------------------------------------- #
    app.add_handler(CallbackQueryHandler(browse.menu_browse, pattern=r"^menu:browse$"))
    app.add_handler(CallbackQueryHandler(browse.favorites, pattern=r"^menu:favs$"))
    app.add_handler(CallbackQueryHandler(browse.browse_deal, pattern=r"^browse:[a-z]+$"))
    app.add_handler(
        CallbackQueryHandler(browse.browse_category, pattern=r"^bcat:[a-z]+:[a-z]+$")
    )
    app.add_handler(CallbackQueryHandler(browse.view_property, pattern=r"^pv:\d+$"))
    app.add_handler(CallbackQueryHandler(browse.similar, pattern=r"^sim:\d+$"))
    app.add_handler(
        CallbackQueryHandler(browse.toggle_favorite, pattern=r"^(fav|unfav):\d+$")
    )
    app.add_handler(CallbackQueryHandler(browse.page, pattern=r"^pg:\d+$"))
    app.add_handler(CallbackQueryHandler(browse.back_to_list, pattern=r"^back:list$"))

    # -- search ----------------------------------------------------------- #
    app.add_handler(CallbackQueryHandler(search.menu_search, pattern=r"^menu:search$"))
    app.add_handler(CallbackQueryHandler(search.apply_filters, pattern=r"^sf:apply$"))
    app.add_handler(CallbackQueryHandler(search.reset_filters, pattern=r"^sf:reset$"))
    app.add_handler(
        CallbackQueryHandler(
            search.filter_callback, pattern=r"^sf:(deal|cat|city|max|rooms|sort):"
        )
    )

    # -- admin ------------------------------------------------------------ #
    app.add_handler(CallbackQueryHandler(admin.panel, pattern=r"^menu:staff$"))
    app.add_handler(CallbackQueryHandler(admin.property_list, pattern=r"^ad:list$"))
    app.add_handler(CallbackQueryHandler(admin.property_list, pattern=r"^al:[a-z]+:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.list_page, pattern=r"^alp:[a-z]+:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.property_card, pattern=r"^ap:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.edit_menu, pattern=r"^edm:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.status_menu, pattern=r"^apst:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.set_status, pattern=r"^st:\d+:[a-z]+$"))
    app.add_handler(CallbackQueryHandler(admin.toggle_featured, pattern=r"^ft:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.delete_confirm, pattern=r"^del:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.delete_yes, pattern=r"^delyes:\d+$"))
    app.add_handler(CallbackQueryHandler(admin.images_menu, pattern=r"^imgs:\d+$"))
    app.add_handler(
        CallbackQueryHandler(admin.image_delete, pattern=r"^imgdel:\d+:\d+$")
    )
    app.add_handler(
        CallbackQueryHandler(admin.images_delete_all, pattern=r"^imgdelall:\d+$")
    )
    app.add_handler(CallbackQueryHandler(admin.export_csv, pattern=r"^ad:export$"))
    app.add_handler(CallbackQueryHandler(admin.stats_panel, pattern=r"^ad:stats$"))
    app.add_handler(CallbackQueryHandler(leads_admin.leads_menu, pattern=r"^ad:leads$"))

    # -- leads (staff) ---------------------------------------------------- #
    app.add_handler(CallbackQueryHandler(leads_admin.leads_list, pattern=r"^lds:[a-z]+:\d+$"))
    app.add_handler(CallbackQueryHandler(leads_admin.leads_list, pattern=r"^ldp:[a-z]+:\d+$"))
    app.add_handler(CallbackQueryHandler(leads_admin.lead_view, pattern=r"^ld:\d+$"))
    app.add_handler(
        CallbackQueryHandler(leads_admin.lead_set_status, pattern=r"^ldst:\d+:[a-z]+$")
    )

    # -- owner ------------------------------------------------------------ #
    app.add_handler(CallbackQueryHandler(owner.panel, pattern=r"^menu:owner$"))
    app.add_handler(CallbackQueryHandler(owner.panel, pattern=r"^ow:panel$"))
    app.add_handler(CallbackQueryHandler(owner.stats_panel, pattern=r"^ow:stats$"))
    app.add_handler(CallbackQueryHandler(owner.admins_panel, pattern=r"^ow:admins$"))
    app.add_handler(CallbackQueryHandler(owner.remove_admin, pattern=r"^owrm:\d+$"))
    app.add_handler(CallbackQueryHandler(owner.users_panel, pattern=r"^ow:users$"))
    app.add_handler(CallbackQueryHandler(owner.users_page, pattern=r"^owu:\d+$"))
    app.add_handler(CallbackQueryHandler(owner.user_card, pattern=r"^owusr:\d+$"))
    app.add_handler(CallbackQueryHandler(owner.toggle_block, pattern=r"^owblk:\d+$"))
    app.add_handler(
        CallbackQueryHandler(owner.broadcast_confirm, pattern=r"^owbc:(send|cancel)$")
    )
    app.add_handler(CallbackQueryHandler(owner.backup, pattern=r"^ow:backup$"))
    app.add_handler(CallbackQueryHandler(owner.audit_panel, pattern=r"^ow:audit$"))
    app.add_handler(CallbackQueryHandler(owner.settings_panel, pattern=r"^ow:settings$"))
    app.add_handler(CallbackQueryHandler(owner.toggle_maintenance, pattern=r"^ow:maint$"))

    # -- fallback --------------------------------------------------------- #
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, common.unknown_text))
