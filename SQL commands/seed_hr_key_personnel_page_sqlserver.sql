-- Rig Personnel (SQL Server): new page Key Personnel Schedule (View, Add, Delete). No one has the right until it is granted under User Rights.
-- Safe to run more than once. Run after `python manage.py migrate`.
INSERT INTO sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'hr.key_personnel', N'Key Personnel Schedule', N'Rig Personnel', 87, 17, 1,1,0,1, 0,0, 1, GETDATE(), GETDATE()
WHERE NOT EXISTS (SELECT 1 FROM sys_menu WHERE menu_key = 'hr.key_personnel');
