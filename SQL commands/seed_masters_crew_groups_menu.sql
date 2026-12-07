-- Masters > HR: new page Rig Crew Groups (the crew groups of a rig: name and hitch). Delete is not available, as in legacy.
-- No one has the right until it is granted under User Rights. Safe to run more than once. Run after `python manage.py migrate`. MySQL syntax.
INSERT INTO sys_menu (menu_key, menu_label, menu_group, group_order, menu_order, view_available, add_available, edit_available, delete_available, export_available, upload_available, is_active, cr_dt, mod_dt)
SELECT 'masters.crew_groups', 'Rig Crew Groups', 'Masters · HR', 20, 14, 1,1,1,0, 1,0, 1, NOW(), NOW()
FROM (SELECT 1) x WHERE NOT EXISTS (SELECT 1 FROM sys_menu WHERE menu_key = 'masters.crew_groups');
