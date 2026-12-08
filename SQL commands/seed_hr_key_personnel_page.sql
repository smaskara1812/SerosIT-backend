-- Rig Personnel (MySQL): new page Key Personnel Schedule (on and off dates of key people per rig; View, Add, Delete).
-- No one has the right until it is granted under User Rights. Safe to run more than once. Run after `python manage.py migrate`.
INSERT INTO serosIT.sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'hr.key_personnel', 'Key Personnel Schedule', 'Rig Personnel', 87, 17, 1,1,0,1, 0,0, 1, NOW(), NOW() FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM serosIT.sys_menu WHERE menu_key = 'hr.key_personnel');
