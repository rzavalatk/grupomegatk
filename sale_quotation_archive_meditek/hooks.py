from odoo import Command


def post_init_hook(env):
    # Exact existing identity only. Never match a display name or grant sales ACLs.
    noely = env['res.users'].sudo().search([
        ('id', '=', 63), ('login', '=', 'nfuentes@meditekhn.com'),
        ('active', '=', True), ('share', '=', False), ('company_ids', 'in', [9]),
    ])
    if noely:
        noely.write({'group_ids': [Command.link(env.ref(
            'sale_quotation_archive_meditek.group_quotation_archiver').id)]})
