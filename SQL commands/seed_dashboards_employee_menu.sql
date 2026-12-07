-- Dashboards (MySQL): new page Employee Dashboard (headcount, attrition and exit analysis of FS employees). No one has the right until it is granted under User Rights.
-- Safe to run more than once. Run after `python manage.py migrate`.
INSERT INTO serosIT.sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'dashboards.employee', 'Employee Dashboard', 'Dashboards', 100, 14, 1,0,0,0, 1,0, 1, NOW(), NOW() FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM serosIT.sys_menu WHERE menu_key = 'dashboards.employee');
