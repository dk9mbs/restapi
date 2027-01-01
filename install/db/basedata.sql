DELETE FROM api_table_field WHERE name='_documents' AND is_virtual=-1;
DELETE FROM api_group_permission WHERE group_id=80 AND table_id=44;
DELETE FROM api_table_field WHERE name='plugin_module_type_id' AND pos=210 AND table_id=9;

INSERT IGNORE INTO api_solution(id,name) VALUES (1,'restapi');
INSERT IGNORE INTO api_solution(id,name) VALUES (2,'customizing');
INSERT IGNORE INTO api_solution(id,name) VALUES (3,'system');

-- MQTT broker profile default (docs/mqtt-relay.md, 5.1). install.sql creates it for existing
-- instances; in a new database api_solution is empty there, so the row is created here,
-- before the api_mqtt_message_bus rows that reference it.
INSERT IGNORE INTO api_mqtt_broker (id,name,host,port,username,password)
    SELECT 'default','Standard',
        COALESCE((SELECT value FROM api_setting WHERE setting='mqtt.host'),''),
        COALESCE(CAST(NULLIF((SELECT value FROM api_setting WHERE setting='mqtt.port'),'') AS INTEGER),1883),
        (SELECT value FROM api_setting WHERE setting='mqtt.username'),
        (SELECT value FROM api_setting WHERE setting='mqtt.password');

-- event types first: api_event_handler references them (MCP handlers below)
INSERT IGNORE INTO api_event_type (id, name) VALUES ('before','On before');
INSERT IGNORE INTO api_event_type (id, name) VALUES ('after','On after');

INSERT IGNORE INTO api_provider (id, name) VALUES ('MANUFACTURER','Manufacturer');
INSERT IGNORE INTO api_provider (id, name) VALUES ('SELF','Self');

INSERT IGNORE INTO api_data_formatter_type (id,name) VALUES (1,'Record');
INSERT IGNORE INTO api_data_formatter_type (id,name) VALUES (2,'Recordset');


INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (1,'Input','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (2,'Dropdown','SELECT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (3,'Date','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (4,'Time','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (5,'DateTime (do not use)','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (6,'Checkbox','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (7,'Button','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (8,'Color','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (9,'Datetime (local)','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (10,'Email','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (11,'Password','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (12,'URL','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (13,'Monat','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (14,'Number','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (16,'Telephone','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (17,'Week','INPUT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (18,'Multiline','TEXTAREA','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (19,'Yes No','BOOLEAN','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (20,'Dropdown (Feste Liste)','SELECTLIST','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (21,'Dropdown (Suche)','SELECTSEARCH','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (100,'nicEdit','NIC-EDIT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (101,'ace Edit','ACE-EDIT','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (200,'SubTable','SUB-TABLE','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (201,'SubTableFile','SUB-TABLE-FILE','{}');
INSERT IGNORE INTO api_table_field_control(id,name,control,control_config) VALUES (300,'Add Document','ADD_DOCUMENT','{}');

UPDATE api_table_field_control SET control_config='{"type": "text"}' WHERE id=1;
UPDATE api_table_field_control SET control_config='{}' WHERE id=2;
UPDATE api_table_field_control SET control_config='{"type": "date"}' WHERE id=3;
UPDATE api_table_field_control SET control_config='{"type": "time"}' WHERE id=4;
UPDATE api_table_field_control SET control_config='{"type": "datetime"}' WHERE id=5;
UPDATE api_table_field_control SET control_config='{"type": "checkbox"}' WHERE id=6;
UPDATE api_table_field_control SET control_config='{"type": "button"}' WHERE id=7;
UPDATE api_table_field_control SET control_config='{"type": "color"}' WHERE id=8;
UPDATE api_table_field_control SET control_config='{"type": "datetime-local"}' WHERE id=9;
UPDATE api_table_field_control SET control_config='{"type": "email"}' WHERE id=10;
UPDATE api_table_field_control SET control_config='{"type": "password"}' WHERE id=11;
UPDATE api_table_field_control SET control_config='{"type": "url"}' WHERE id=12;
UPDATE api_table_field_control SET control_config='{"type": "month"}' WHERE id=13;
UPDATE api_table_field_control SET control_config='{"type": "number"}' WHERE id=14;
UPDATE api_table_field_control SET control_config='{"type": "tel"}' WHERE id=16;
UPDATE api_table_field_control SET control_config='{"type": "week"}' WHERE id=17;
UPDATE api_table_field_control SET control_config='{}' WHERE id=18;
UPDATE api_table_field_control SET control_config='{"true_value": -1}' WHERE id=19;
UPDATE api_table_field_control SET control_config='{}' WHERE id=20;
UPDATE api_table_field_control SET control_config='{}' WHERE id=21;

UPDATE api_table_field_control SET control_config='{}' WHERE id=100;
UPDATE api_table_field_control SET control_config='{}' WHERE id=101;
UPDATE api_table_field_control SET control_config='{}' WHERE id=200;
UPDATE api_table_field_control SET control_config='{}' WHERE id=201;
UPDATE api_table_field_control SET control_config='{}' WHERE id=300;


INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('default','Default',1) ON DUPLICATE KEY UPDATE control_id=1;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('string','String',1) ON DUPLICATE KEY UPDATE control_id=1;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('int','Int',14) ON DUPLICATE KEY UPDATE control_id=14;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('datetime','DateTime',9) ON DUPLICATE KEY UPDATE control_id=9;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('date','Date',3) ON DUPLICATE KEY UPDATE control_id=3;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('time','Time',4) ON DUPLICATE KEY UPDATE control_id=4;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('decimal','Decimal',14) ON DUPLICATE KEY UPDATE control_id=14;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('timestamp','Timestamp',9) ON DUPLICATE KEY UPDATE control_id=9;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('multiline','String (multiline)',100) ON DUPLICATE KEY UPDATE control_id=100;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('boolean','Boolean',6) ON DUPLICATE KEY UPDATE control_id=6;
INSERT IGNORE INTO api_table_field_type(id, name, control_id) VALUES ('lookup','Lookup',2) ON DUPLICATE KEY UPDATE control_id=2;

/* api_activity_app */
INSERT IGNORE INTO api_activity_app (id, name) VALUES ('NEXTCLOUD', 'Nextcloud');

/* currency */
INSERT IGNORE INTO api_currency (id,iso_code,numeric_code, name, symbol, exchange_rate) 
    VALUES (1,'EUR', 978, 'Euro', '€', 1);

INSERT IGNORE INTO api_currency (id,iso_code,numeric_code, name, symbol, exchange_rate) 
    VALUES (2,'USD', 840, 'US Dollar', '$', 0.87);

INSERT IGNORE INTO api_setting(setting,value,description,solution_id) 
    VALUES ('currency.base_currency_id','1','Base currency ID',1);

/* HTTP Headers */
INSERT IGNORE INTO api_http_header_scope(id, name) VALUES (1,'API');
INSERT IGNORE INTO api_http_header_scope(id, name) VALUES (2,'Portal');
INSERT IGNORE INTO api_http_header_scope(id, name) VALUES (3,'UI');

INSERT IGNORE INTO api_http_header(id,name,value,enabled,scope_id) VALUES (1, 'Access-Control-Allow-Origin','*',0,1);
INSERT IGNORE INTO api_http_header(id,name,value,enabled,scope_id) VALUES (2, 'Access-Control-Allow-Methods','GET,POST,PUT',0,1);
INSERT IGNORE INTO api_http_header(id,name,value,enabled,scope_id) VALUES (3, 'Access-Control-Allow-Credentials','true',0,1);
INSERT IGNORE INTO api_http_header(id,name,value,enabled,scope_id) VALUES (4, 'Access-Control-Allow-Headers','',0,1);
INSERT IGNORE INTO api_http_header(id,name,value,enabled,scope_id) VALUES (5, 'Access-Control-Expose-Headers','*',0,1);

/* lookup function */
INSERT IGNORE INTO api_table_field_lookup_function (id, name) VALUES (1, 'SUM');
INSERT IGNORE INTO api_table_field_lookup_function (id, name) VALUES (2, 'COUNT');
INSERT IGNORE INTO api_table_field_lookup_function (id, name) VALUES (3, 'AVG');


INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (1,'Dummy','dummy','dummy','id','int','name',-1);

/* test table whose alias differs from the table name, id 999 is reserved for it */
INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (999,'Dummy (Alias)','dummy_alias','dummy_table','id','int','name',0);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (2,'Benutzer','api_user','api_user','id','int','username',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name, enable_audit_log)
    VALUES (3,'Gruppe','api_group','api_group','id','int','groupname',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (4,'Benutzerzuordnung','api_user_group','api_user_group','id','int','user_id',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (5,'Berechtigung','api_group_permission','api_group_permission','id','int','group_id',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (7,'Sitzung','api_session', 'api_session','id','int','id',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (8,'Portal','api_portal', 'api_portal','id','string','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (9,'Eventhandler','api_event_handler', 'api_event_handler','id','int','publisher',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (10,'Tabelle','api_table', 'api_table','id','int','table_name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (11,'Ansichten Type','api_table_view_type', 'api_table_view_type','id','string','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (12,'Ansicht','api_table_view', 'api_table_view','id','string','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (13,'Feld','api_table_field', 'api_table_field','id','int','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (14,'Feldtyp','api_table_field_type', 'api_table_field_type','id','string','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (15,'App','api_ui_app', 'api_ui_app','id','int','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (16,'Navigations Itemtyp','api_ui_app_nav_item_type', 'api_ui_app_nav_item_type','id','int','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (17,'Navigations Item','api_ui_app_nav_item', 'api_ui_app_nav_item','id','int','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (18,'Inhaltstyp','api_portal_content_type', 'api_portal_content_type','id','int','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (19,'Inhalt','api_portal_content', 'api_portal_content','id','int','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (20,'Datei','api_file', 'api_file','id','int','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (21,'Einstellung','api_setting', 'api_setting','id','int','setting',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (22,'WWW Host','api_portal_host', 'api_portal_host','id','int','host',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (23,'Log','api_process_log', 'api_process_log','id','string','id',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (24,'Feld Element','api_table_field_control', 'api_table_field_control','id','int','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (25,'Lösung','api_solution', 'api_solution','id','int','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (26,'Log','api_process_log_status', 'api_process_log_status','id','int','name',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (27,'Provider','api_provider', 'api_provider','id','string','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (28,'Datei-Import-Definition','api_file_import_definition', 'api_file_import_definition','id','string','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (29,'Daten Formatierungs Typen','api_data_formatter_type', 'api_data_formatter_type','id','int','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (30,'Daten Formatierungen','api_data_formatter', 'api_data_formatter','id','int','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (31,'API Keys','api_user_apikey', 'api_user_apikey','id','string','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (32,'Message Bus Listener','api_mqtt_message_bus', 'api_mqtt_message_bus','id','int','topic',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (33,'EMail Mailbox','api_email_mailbox', 'api_email_mailbox','id','string','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (34,'EMail Mailbox Typen','api_email_mailbox_type', 'api_email_mailbox_type','id','string','name',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (35,'EMail','api_email', 'api_email','id','int','subject',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (36,'EMailparts','api_email_part', 'api_email_part','id','int','content_type',-1);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (37,'EMail Header','api_email_header', 'api_email_header','id','int','key',0);

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (38,'Eventhandler Status','api_event_handler_status', 'api_event_handler_status','id','string','name',0);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (39,'Datensatz Berechtigungs Typ','api_group_rec_permission_type','api_group_rec_permission_type','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (40,'Datensatz Berechtigung','api_group_rec_permission','api_group_rec_permission','id','int','group_id',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (41,'Aktivitäts Status','api_activity_status','api_activity_status','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (42,'Aktivitäts Typ','api_activity_type','api_activity_type','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (43,'Aktivitäts Boards','api_activity_board','api_activity_board','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log,enable_record_permission,enable_dms)
    VALUES (44,'Aktivität','api_activity','api_activity','id','int','subject',0,-1,-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (45,'Aktivität Lane','api_activity_lane','api_activity_lane','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (46,'Datensatz Verknüpfungen','api_record_reference','api_record_reference','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (47,'Aufwand Einheit (Aktivität)','api_activity_effort_unit','api_activity_effort_unit','id','string','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (48,'Währungen','api_currency','api_currency','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (49,'Lookup funktionen','api_table_field_lookup_function','api_table_field_lookup_function','id','int','name',-1);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (50,'HTTP Header (Bereiche)','api_http_header_scope','api_http_header_scope','id','int','name',0);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (51,'HTTP Header','api_http_header','api_http_header','id','int','name',0);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (52,'Datensatz Meta Typen','api_record_meta_type','api_record_meta_type','id','int','name',0);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (53,'Datensatz Meta Daten','api_record_meta','api_record_meta','id','int','foreign_sys_row_id',0);

INSERT IGNORE INTO api_table (id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (54,'Externe Aktivitäten app','api_activity_app','api_activity_app','id','string','name',0);


-- MCP Server: Tool-Definitionen (table-id 55)
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (55,'MCP Tool','api_mcp_tool','api_mcp_tool','id','int','name',-1);

-- Eigener MCP-Benutzer mit minimalen Rechten (nur lesen: api_table, api_mcp_tool).
-- Weitere Tabellen für MCP über api_group_permission der Gruppe 'mcp' (id 101) freigeben.
-- Das Passwort ist ein zufälliger Wert: Anmeldung nur über den API-Key.
-- RANDOM_BYTES() benötigt MariaDB >= 10.10 bzw. MySQL >= 5.6.17.
INSERT IGNORE INTO api_user (id,username,password,disabled,is_admin) VALUES (101,'mcp',SHA2(RANDOM_BYTES(32),256),0,0);
INSERT IGNORE INTO api_group (id,groupname,is_admin) VALUES (101,'mcp',0);
INSERT IGNORE INTO api_user_group (user_id,group_id) VALUES (101,101);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_read) VALUES (101,10,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_read) VALUES (101,55,-1);

-- API-Key einmalig erzeugen (install.sh trägt ihn in /etc/restapi/mcp.<instance>.env ein)
INSERT INTO api_user_apikey (id,user_id,name)
    SELECT SHA2(RANDOM_BYTES(32),256),101,'mcp' FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_user_apikey WHERE user_id=101 AND name='mcp');

-- Schema-Action für list_tables/describe_table (Plugin plugins/api_mcp_schema.py).
-- Liefert nur Tabellen, die der aufrufende Benutzer laut api_group_permission lesen darf.
-- api_event_handler has no unique key: insert only once, otherwise every run of install.sh
-- adds another handler and the action runs several times per call
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_mcp_schema','api_mcp_schema','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_mcp_schema' AND event='execute' AND plugin_module_name='api_mcp_schema');


-- ------------------------------------------------------------------ Beispiel-Tool
-- 1. Plugin als Action registrieren (wie jede andere Action unter /v1.0/action/<action>)
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_mcp_demo','api_mcp_demo','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_mcp_demo' AND event='execute' AND plugin_module_name='api_mcp_demo');

-- Remove duplicates of both handlers from earlier runs of install.sh (keeps the lowest id).
DELETE l FROM api_process_log l
    INNER JOIN api_event_handler h ON h.id=l.event_handler_id
    INNER JOIN api_event_handler k ON k.publisher=h.publisher AND k.event=h.event
        AND k.plugin_module_name=h.plugin_module_name AND k.id<h.id
    WHERE h.publisher IN ('api_mcp_schema','api_mcp_demo') AND h.publisher=h.plugin_module_name;
DELETE h FROM api_event_handler h
    INNER JOIN api_event_handler k ON k.publisher=h.publisher AND k.event=h.event
        AND k.plugin_module_name=h.plugin_module_name AND k.id<h.id
    WHERE h.publisher IN ('api_mcp_schema','api_mcp_demo') AND h.publisher=h.plugin_module_name;

-- 2. Als MCP-Tool veröffentlichen
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,solution_id)
    VALUES ('api_mcp_demo',
    'Demo-Tool: liefert eine Begrüßung und den angemeldeten Benutzer. Nur zum Testen der MCP-Anbindung.',
    'api_mcp_demo',
    '{"type":"object","properties":{}}',
    -1,1);

-- ------------------------------------------------------------------ Async actions (docs/process-result.md)
-- Status and result of an async action by its job id ($async)
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_process_get_result','api_process_get_result','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_process_get_result' AND event='execute' AND plugin_module_name='api_process_get_result');

-- Which actions of the MCP tools have async handlers (hint in the description, mcpservice.py)
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_mcp_async_actions','api_mcp_async_actions','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_mcp_async_actions' AND event='execute' AND plugin_module_name='api_mcp_async_actions');

INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,output_schema,is_read_only,solution_id)
    VALUES ('api_process_get_result',
    'Liefert Status und Ergebnis eines asynchron gestarteten Tools. Eingabe: die process_id aus $async. status waiting oder running: später erneut fragen. done: Ergebnis steht in output. error: Fehlertext in error_text.',
    'api_process_get_result',
    '{"type":"object","properties":{"process_id":{"type":"string","description":"process_id aus $async"}},"required":["process_id"]}',
    '{"type":"object","properties":{"process_id":{"type":"string","description":"Job-ID"},"status":{"type":"string","enum":["waiting","running","done","error"],"description":"waiting/running: später erneut fragen, done: Ergebnis in output, error: Fehlertext in error_text"},"output":{"type":["object","null"],"description":"output der Aktion, bei waiting/running leer"},"error_text":{"type":["string","null"],"description":"Fehlertext bei status error"},"transcript":{"type":["object","array","null"],"description":"Verlauf eines KI-Agenten-Laufs, nur bei Agenten"}},"required":["process_id","status","output","error_text"]}',
    -1,1);

-- transcript of agent runs in the output_schema of api_process_get_result (docs/ai-agent.md, 4.10), only if missing
UPDATE api_mcp_tool SET output_schema=JSON_SET(output_schema, '$.properties.transcript',
        JSON_QUERY('{"t":{"type":["object","array","null"],"description":"Verlauf eines KI-Agenten-Laufs, nur bei Agenten"}}', '$.t'))
    WHERE name='api_process_get_result' AND solution_id=1 AND JSON_VALID(output_schema)
        AND JSON_EXISTS(output_schema, '$.properties') AND NOT JSON_EXISTS(output_schema, '$.properties.transcript');

-- output_schema of the demo tool, only if missing (docs/mcp-output-schema.md)
UPDATE api_mcp_tool SET output_schema='{"type":"object","properties":{"message":{"type":"string","description":"Begrüßung"},"username":{"type":"string","description":"Angemeldeter Benutzer (der MCP-Benutzer)"}},"required":["message","username"]}'
    WHERE name='api_mcp_demo' AND (output_schema IS NULL OR output_schema='');

-- ------------------------------------------------------------------ Data tools (docs/mcp-data-tools.md)
-- Generic table tools for MCP and agents, run with the rights of the caller.
-- api_event_handler has no unique key: insert only once
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_data_query','api_data_query','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_data_query' AND event='execute' AND plugin_module_name='api_data_query');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_data_get','api_data_get','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_data_get' AND event='execute' AND plugin_module_name='api_data_get');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_data_insert','api_data_insert','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_data_insert' AND event='execute' AND plugin_module_name='api_data_insert');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_data_update','api_data_update','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_data_update' AND event='execute' AND plugin_module_name='api_data_update');

-- Tools: insert once, description, action and schema always on the state of the core
-- (is_enabled and is_agent_default stay as the administrator set them)
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('list_tables','Listet alle Tabellen, die gelesen werden dürfen: technischer Name (table), Klartext (label), ID- und Beschreibungsfeld sowie ob Anlegen/Ändern/Löschen erlaubt ist. Immer zuerst aufrufen, um die passende Tabelle zu finden. Danach describe_table, dann query_records oder get_record mit exakt diesen Namen; Tabellen- und Feldnamen nie raten.','api_mcp_schema','{"type":"object","properties":{}}',-1,-1,1);
UPDATE api_mcp_tool SET description='Listet alle Tabellen, die gelesen werden dürfen: technischer Name (table), Klartext (label), ID- und Beschreibungsfeld sowie ob Anlegen/Ändern/Löschen erlaubt ist. Immer zuerst aufrufen, um die passende Tabelle zu finden. Danach describe_table, dann query_records oder get_record mit exakt diesen Namen; Tabellen- und Feldnamen nie raten.',action='api_mcp_schema',
    input_schema='{"type":"object","properties":{}}',
    is_read_only=-1
    WHERE name='list_tables' AND solution_id=1;
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('describe_table','Beschreibt die Felder einer Tabelle: name, label, type, is_primary_key, allow_null, is_read_only und references (Tabelle, auf die ein *_id-Feld verweist). Vor query_records aufrufen, damit die Feldnamen stimmen.','api_mcp_schema','{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"}},"required":["table"]}',-1,-1,1);
UPDATE api_mcp_tool SET description='Beschreibt die Felder einer Tabelle: name, label, type, is_primary_key, allow_null, is_read_only und references (Tabelle, auf die ein *_id-Feld verweist). Vor query_records aufrufen, damit die Feldnamen stimmen.',action='api_mcp_schema',
    input_schema='{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"}},"required":["table"]}',
    is_read_only=-1
    WHERE name='describe_table' AND solution_id=1;
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('query_records','Liest Datensätze einer Tabelle (Ergebnis in records). fields leer = alle Felder. Zu jedem Feld kommt zusätzlich __<feld>@formatted_value, bei Feldern mit references außerdem __<feld>@name (Klartext des verwiesenen Datensatzes, spart eine zweite Abfrage). Höchstens limit Zeilen; truncated true heißt, es gibt mehr Treffer: dann den Filter enger fassen.','api_data_query','{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"fields":{"type":"array","items":{"type":"string"},"description":"Feldnamen aus describe_table, leer = alle Felder"},"conditions":{"type":"array","items":{"type":"object","properties":{"field":{"type":"string","description":"Spaltenname, z. B. last_scan_on"},"value":{"type":["string","number","integer","boolean","null"],"description":"Vergleichswert (bei null/notnull leer)"},"operator":{"type":"string","enum":["eq","neq","geq","leq","=","<>",">=","<=","null","notnull","like","startsWith","endsWith","contains","lastXminutes","lastXhours","lastXdays","lastXmonth","lastXyears","olderThenXMinutes","olderThenXHours"],"default":"eq","description":"Vergleich, Vorgabe eq"}},"required":["field"]},"description":"Bedingungen, verknüpft mit filter_type"},"filter_type":{"type":"string","enum":["and","or"],"default":"and","description":"Verknüpfung der Bedingungen"},"limit":{"type":"integer","minimum":1,"description":"Höchstzahl der Zeilen; ohne Angabe und nach oben begrenzt durch den Betreiber"}},"required":["table"]}',-1,-1,1);
UPDATE api_mcp_tool SET description='Liest Datensätze einer Tabelle (Ergebnis in records). fields leer = alle Felder. Zu jedem Feld kommt zusätzlich __<feld>@formatted_value, bei Feldern mit references außerdem __<feld>@name (Klartext des verwiesenen Datensatzes, spart eine zweite Abfrage). Höchstens limit Zeilen; truncated true heißt, es gibt mehr Treffer: dann den Filter enger fassen.',action='api_data_query',
    input_schema='{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"fields":{"type":"array","items":{"type":"string"},"description":"Feldnamen aus describe_table, leer = alle Felder"},"conditions":{"type":"array","items":{"type":"object","properties":{"field":{"type":"string","description":"Spaltenname, z. B. last_scan_on"},"value":{"type":["string","number","integer","boolean","null"],"description":"Vergleichswert (bei null/notnull leer)"},"operator":{"type":"string","enum":["eq","neq","geq","leq","=","<>",">=","<=","null","notnull","like","startsWith","endsWith","contains","lastXminutes","lastXhours","lastXdays","lastXmonth","lastXyears","olderThenXMinutes","olderThenXHours"],"default":"eq","description":"Vergleich, Vorgabe eq"}},"required":["field"]},"description":"Bedingungen, verknüpft mit filter_type"},"filter_type":{"type":"string","enum":["and","or"],"default":"and","description":"Verknüpfung der Bedingungen"},"limit":{"type":"integer","minimum":1,"description":"Höchstzahl der Zeilen; ohne Angabe und nach oben begrenzt durch den Betreiber"}},"required":["table"]}',
    is_read_only=-1
    WHERE name='query_records' AND solution_id=1;
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('get_record','Liest genau einen Datensatz (Ergebnis in record) anhand des Werts seines ID-Felds (id_field aus list_tables).','api_data_get','{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"record_id":{"type":["string","integer"],"description":"Wert des ID-Felds (id_field aus list_tables)"}},"required":["table","record_id"]}',-1,-1,1);
UPDATE api_mcp_tool SET description='Liest genau einen Datensatz (Ergebnis in record) anhand des Werts seines ID-Felds (id_field aus list_tables).',action='api_data_get',
    input_schema='{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"record_id":{"type":["string","integer"],"description":"Wert des ID-Felds (id_field aus list_tables)"}},"required":["table","record_id"]}',
    is_read_only=-1
    WHERE name='get_record' AND solution_id=1;
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('insert_record','Legt einen Datensatz an. sys_row_id wird automatisch vergeben und darf nicht gesetzt werden. Der Platzhalter {now} als Wert setzt den aktuellen Zeitstempel. Liefert rows_affected und inserted_id.','api_data_insert','{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"values":{"type":"object","description":"Feldname und Wert, Feldnamen aus describe_table","additionalProperties":{"type":["string","number","integer","boolean","null"]}}},"required":["table","values"]}',0,-1,1);
UPDATE api_mcp_tool SET description='Legt einen Datensatz an. sys_row_id wird automatisch vergeben und darf nicht gesetzt werden. Der Platzhalter {now} als Wert setzt den aktuellen Zeitstempel. Liefert rows_affected und inserted_id.',action='api_data_insert',
    input_schema='{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"values":{"type":"object","description":"Feldname und Wert, Feldnamen aus describe_table","additionalProperties":{"type":["string","number","integer","boolean","null"]}}},"required":["table","values"]}',
    is_read_only=0
    WHERE name='insert_record' AND solution_id=1;
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('update_record','Ändert Felder eines Datensatzes anhand des Werts seines ID-Felds (id_field aus list_tables). Das ID-Feld und sys_row_id in values werden ignoriert. Liefert rows_affected.','api_data_update','{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"record_id":{"type":["string","integer"],"description":"Wert des ID-Felds (id_field aus list_tables)"},"values":{"type":"object","description":"Feldname und Wert, Feldnamen aus describe_table","additionalProperties":{"type":["string","number","integer","boolean","null"]}}},"required":["table","record_id","values"]}',0,-1,1);
UPDATE api_mcp_tool SET description='Ändert Felder eines Datensatzes anhand des Werts seines ID-Felds (id_field aus list_tables). Das ID-Feld und sys_row_id in values werden ignoriert. Liefert rows_affected.',action='api_data_update',
    input_schema='{"type":"object","properties":{"table":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"record_id":{"type":["string","integer"],"description":"Wert des ID-Felds (id_field aus list_tables)"},"values":{"type":"object","description":"Feldname und Wert, Feldnamen aus describe_table","additionalProperties":{"type":["string","number","integer","boolean","null"]}}},"required":["table","record_id","values"]}',
    is_read_only=0
    WHERE name='update_record' AND solution_id=1;

-- api_process_get_result belongs to every agent (docs/ai-agent.md, decision 5). Only on the first
-- run of this block (the settings below are still missing), so a change by the administrator stays.
UPDATE api_mcp_tool SET is_agent_default=-1 WHERE name='api_process_get_result' AND solution_id=1 AND is_agent_default=0
    AND NOT EXISTS (SELECT 1 FROM api_setting WHERE setting='core.data_tools.default_limit');

-- rows of query_records, only if missing
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('core.data_tools.default_limit','100','Zeilen von query_records ohne limit',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('core.data_tools.max_limit','1000','Höchstzahl der Zeilen von query_records',1);



-- ------------------------------------------------------------------ Module store (docs/module-store.md)
INSERT IGNORE INTO api_solution_store_status(id,name) VALUES ('AVAILABLE','im Katalog, nicht installiert');
INSERT IGNORE INTO api_solution_store_status(id,name) VALUES ('INSTALLED','installiert, neuester bekannter Stand');
INSERT IGNORE INTO api_solution_store_status(id,name) VALUES ('UPDATE','installiert, Update vorhanden');
INSERT IGNORE INTO api_solution_store_status(id,name) VALUES ('LOCAL','installiert aus dem Dateisystem');
INSERT IGNORE INTO api_solution_store_status(id,name) VALUES ('ERROR','Fehler bei Prüfung oder Installation');

INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (56,'Modul-Store','api_solution_store','api_solution_store','id','int','name',0);
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (57,'Modul-Store Status','api_solution_store_status','api_solution_store_status','id','string','name',0);

UPDATE api_table SET description='Installierte Lösungen (Module) mit installiertem Commit, Zeitpunkt und Quelle (github oder Ordner)'
    WHERE id=25 AND (description IS NULL OR description='');
UPDATE api_table SET description='Katalog der Module auf GitHub (Modul-Store): Adresse, neuester Commit und Status im Vergleich zur installierten Lösung'
    WHERE id=56 AND (description IS NULL OR description='');
UPDATE api_table SET description='Status eines Moduls im Modul-Store'
    WHERE id=57 AND (description IS NULL OR description='');

/* api_solution */
call api_proc_create_table_field_instance(25,100, 'id','ID','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(25,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(25,300, 'installed_commit','Installierter Commit','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(25,400, 'installed_on','Installiert am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(25,500, 'installed_from','Installiert aus','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(25,600, 'solution_key','Kurzname (ai/)','string',1,'{"disabled": true}', @out_value);

/* api_solution_store_status */
call api_proc_create_table_field_instance(57,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(57,200, 'name','Name','string',1,'{"disabled": false}', @out_value);

/* api_solution_store */
call api_proc_create_table_field_instance(56,100, 'id','ID (Solution-ID)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(56,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(56,300, 'description','Beschreibung','multiline',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(56,400, 'repo_url','Repository (GitHub)','string',12,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(56,500, 'ref','Branch oder Tag','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(56,600, 'sub_path','Unterverzeichnis','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(56,700, 'latest_commit','Neuester Commit','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(56,800, 'checked_on','Geprüft am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(56,900, 'status_id','Status','string',2,'{"disabled": true}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution_store_status', referenced_table_id=57, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(56,1000, 'status_info','Meldung','multiline',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(56,1100, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(56,1200, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;

-- Vorbelegung: Module der restapi auf GitHub. INSERT IGNORE: eine selbst geänderte Adresse bleibt erhalten.
INSERT IGNORE INTO api_solution_store(id,name,description,repo_url,ref,sub_path,status_id,solution_id)
    VALUES (10000,'IoTSensorNet','Sensoren, Aktoren, Displays','https://github.com/dk9mbs/IoTSensorNet','master','restapi','AVAILABLE',1);
INSERT IGNORE INTO api_solution_store(id,name,description,repo_url,ref,sub_path,status_id,solution_id)
    VALUES (10001,'tuxlog','Logbuch für den Amateurfunk','https://github.com/dk9mbs/tuxlog','master','restapi','AVAILABLE',1);
INSERT IGNORE INTO api_solution_store(id,name,description,repo_url,ref,sub_path,status_id,solution_id)
    VALUES (10003,'Kassenbuch','Kassenbuch und Bankimport','https://github.com/dk9mbs/restapi.bank','main','','AVAILABLE',1);
INSERT IGNORE INTO api_solution_store(id,name,description,repo_url,ref,sub_path,status_id,solution_id)
    VALUES (10007,'Entsorgungskalender','Abfuhrtermine, täglicher Import und Dashboard-Kachel','https://github.com/dk9mbs/restapi.trashcalendar','main','','AVAILABLE',1);
-- Schon von Hand installierte Module (Zeile in api_solution ohne Commit) stehen auf LOCAL
UPDATE api_solution_store s INNER JOIN api_solution a ON a.id=s.id
    SET s.status_id='LOCAL' WHERE s.status_id='AVAILABLE' AND a.installed_commit IS NULL;

-- ------------------------------------------------------------------ MQTT broker profiles (docs/mqtt-relay.md)
-- api_mqtt_broker holds passwords: no audit log, no group permissions (admins only), no plugins on the table
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (58,'MQTT Broker','api_mqtt_broker','api_mqtt_broker','id','string','name',0);
UPDATE api_table SET enable_audit_log=0 WHERE id=58;
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (59,'Remote-Aktionen (Rechte)','remote_action_permission','remote_action_permission','id','int','name',-1);

UPDATE api_table SET description='MQTT-Broker (Profile) für msgservice und api.mqtt: default ist der lokale Broker, relay der Relay-Broker zwischen Instanzen'
    WHERE id=58 AND (description IS NULL OR description='');
UPDATE api_table SET description='Rechteträger für Remote-Aktionen ohne fachlich passende Tabelle'
    WHERE id=59 AND (description IS NULL OR description='');

/* api_mqtt_broker */
call api_proc_create_table_field_instance(58,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,300, 'host','Host','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,400, 'port','Port','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,500, 'use_tls','TLS','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,600, 'ca_file','CA-Datei','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,700, 'username','Benutzer','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,800, 'password','Passwort','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,900, 'client_id','Client-ID (msgservice)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,1000, 'clean_session','Clean Session','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,1100, 'keepalive','Keepalive (s)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,1200, 'qos','QoS','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,1300, 'run_as_user_id','Benutzer für Plugins','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_user', referenced_table_id=2, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(58,1400, 'status_topic','Status-Topic (Präsenz)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,1500, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(58,1600, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;

/* remote_action_permission */
call api_proc_create_table_field_instance(59,100, 'id','ID','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(59,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
INSERT IGNORE INTO remote_action_permission(id,name) VALUES (1,'Remote-Aktionen');


-- ------------------------------------------------------------------ Schedules with cron (docs/core-ai-preparation.md, 5)
-- write access for administrators only (no group permissions)
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (60,'Zeitpläne','api_schedule','api_schedule','id','int','name',-1);
UPDATE api_table SET description='Zeitpläne mit Cron-Ausdruck oder Sonnenereignis (cron: z. B. 0 7 * * 1-5, $sunrise, $sunset-30): startet eine Aktion zu festen Terminen (Scheduler api_scheduler im Minuten-Timer). run_once=-1: nur beim nächsten Termin, danach is_enabled=0'
    WHERE id=60 AND (description IS NULL OR description='' OR description='Zeitpläne mit Cron-Ausdruck: startet eine Aktion zu festen Terminen (Scheduler api_scheduler im Minuten-Timer)'
        OR description='Zeitpläne mit Cron-Ausdruck oder Sonnenereignis (cron: z. B. 0 7 * * 1-5, $sunrise, $sunset-30): startet eine Aktion zu festen Terminen (Scheduler api_scheduler im Minuten-Timer)');

call api_proc_create_table_field_instance(60,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(60,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(60,300, 'cron','Cron-Ausdruck','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(60,400, 'action','Aktion','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(60,500, 'input','Eingabe (JSON)','multiline',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(60,600, 'min_interval_minutes','Mindestabstand (Minuten)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(60,650, 'run_once','Nur einmal','int',19,'{"disabled": false, "default": 0}', @out_value);
call api_proc_create_table_field_instance(60,700, 'owner_id','Besitzer','int',2,'{"disabled": true}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_user', referenced_table_id=2, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(60,800, 'last_run_on','Letzter Termin','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(60,900, 'next_run_on','Nächster Termin','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(60,1000, 'is_enabled','Aktiv','int',19,'{"disabled": false, "default": -1}', @out_value);
call api_proc_create_table_field_instance(60,1100, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;


INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('core.scheduler.timezone','Europe/Berlin','Zeitzone der Cron-Ausdrücke in api_schedule',1);
-- location for $sunrise/$sunset in api_schedule: default Salzgitter, change it per instance (existing values stay)
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('core.location.latitude','52.15','Breitengrad der Instanz für $sunrise/$sunset in api_schedule (dezimal, Nord positiv)',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('core.location.longitude','10.33','Längengrad der Instanz für $sunrise/$sunset in api_schedule (dezimal, Ost positiv)',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('core.process_log.keep_hours','1','Aufbewahrung der Einträge in api_process_log in Stunden (api_clear_log, ganze Zahl ab 1)',1);
UPDATE api_setting SET description='Aufbewahrung der Einträge in api_process_log in Stunden (api_clear_log, ganze Zahl ab 1)'
    WHERE setting='core.process_log.keep_hours' AND description=LEFT('Aufbewahrung der Einträge in api_process_log in Stunden (api_clear_log, ganze Zahl ab 1)',50);

-- api.ai (docs/core-ai-preparation.md, 7.5): only if missing, existing values stay.
-- ai.model is only a start value: the model is set here, not in code.
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.provider','claude','Anbieter des Sprachmodells für api.ai (vorerst nur claude)',1);
UPDATE api_setting SET description='Anbieter des Sprachmodells für api.ai (vorerst nur claude)'
    WHERE setting='ai.provider' AND description=LEFT('Anbieter des Sprachmodells für api.ai (vorerst nur claude)',50);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.model','claude-sonnet-5-5','Modell für api.ai, wird bei jedem Aufruf gelesen',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.api_key','','API-Schlüssel für api.ai (nur für Administratoren lesbar)',1);
UPDATE api_setting SET description='API-Schlüssel für api.ai (nur für Administratoren lesbar)'
    WHERE setting='ai.api_key' AND description=LEFT('API-Schlüssel für api.ai (nur für Administratoren lesbar)',50);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.max_tokens','4096','Höchstens erzeugte Tokens je Aufruf von api.ai',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.timeout_sec','60','Timeout je Aufruf von api.ai in Sekunden',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.context_max_bytes','65536','Größengrenze je Kontextdatei von api.ai.context',1);

-- api_event_handler has no unique key: insert only once (see the MCP handlers)
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_schedule_validate','api_schedule','insert','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_schedule' AND event='insert' AND plugin_module_name='api_schedule_validate');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_schedule_validate','api_schedule','update','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_schedule' AND event='update' AND plugin_module_name='api_schedule_validate');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,run_async,is_single_instance,solution_id)
    SELECT 'api_scheduler','$timer_every_minute','execute','after',0,-1,1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='$timer_every_minute' AND event='execute' AND plugin_module_name='api_scheduler');

-- ------------------------------------------------------------------ Table actions (docs/table-actions.md)
-- write access for administrators only (no group permissions); clients read them with api_table_action_list
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (63,'Tabellenaktionen','api_table_action','api_table_action','id','int','label',-1);
UPDATE api_table SET description='Datensatzbezogene Aktionen je Tabelle für beliebige Clients: auflisten mit der Aktion api_table_action_list, ausführen mit api_table_action_execute (table_alias, id, name). permission read oder update: nötiges Recht auf die Tabelle'
    WHERE id=63 AND (description IS NULL OR description='' OR description='Datensatzbezogene Aktionen je Tabelle für beliebige Clients: auflisten mit der Aktion api_table_action_list, ausführen mit api_table_action_execute (table, id, name). permission read oder update: nötiges Recht auf die Tabelle');

call api_proc_create_table_field_instance(63,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(63,200, 'table_id','Tabelle','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_table', referenced_table_id=10, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(63,300, 'name','Name (Schlüssel)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(63,400, 'label','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(63,500, 'description','Beschreibung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(63,600, 'action','Aktion','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(63,700, 'input','Eingabe (JSON)','multiline',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(63,800, 'permission','Benötigtes Recht (read/update)','string',1,'{"disabled": false, "default": "read"}', @out_value);
call api_proc_create_table_field_instance(63,850, 'accept_client_data','Daten des Clients annehmen (client_data)','int',19,'{"disabled": false, "default": 0}', @out_value);
call api_proc_create_table_field_instance(63,900, 'position','Position','int',14,'{"disabled": false, "default": 100}', @out_value);
call api_proc_create_table_field_instance(63,1000, 'is_enabled','Aktiv','int',19,'{"disabled": false, "default": -1}', @out_value);
call api_proc_create_table_field_instance(63,1100, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;

-- api_event_handler has no unique key: insert only once
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_table_action_validate','api_table_action','insert','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_table_action' AND event='insert' AND plugin_module_name='api_table_action_validate');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_table_action_validate','api_table_action','update','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_table_action' AND event='update' AND plugin_module_name='api_table_action_validate');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_table_action_list','api_table_action_list','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_table_action_list' AND event='execute' AND plugin_module_name='api_table_action_list');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_table_action_execute','api_table_action_execute','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_table_action_execute' AND event='execute' AND plugin_module_name='api_table_action_execute');

-- Additional data of a record (api_record_meta) for the panel in the record form (docs/record-meta.md)
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_record_meta_list','api_record_meta_list','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_record_meta_list' AND event='execute' AND plugin_module_name='api_record_meta_list');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_record_meta_set','api_record_meta_set','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_record_meta_set' AND event='execute' AND plugin_module_name='api_record_meta_set');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_record_meta_delete','api_record_meta_delete','execute','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_record_meta_delete' AND event='execute' AND plugin_module_name='api_record_meta_delete');

-- ------------------------------------------------------------------ Record meta types (docs/record-meta.md)
-- Beschreibung KI: nur füllen, wenn leer, eigene Texte bleiben stehen
UPDATE api_record_meta_type SET description='Zeitpunkt, an dem der Datensatz erstellt wurde (Datum).'
    WHERE id=1 AND COALESCE(description,'')='';
UPDATE api_record_meta_type SET description='Zeitpunkt, an dem der Datensatz erstellt wurde (Uhrzeit).'
    WHERE id=2 AND COALESCE(description,'')='';
UPDATE api_record_meta_type SET description='Benutzer, der den Datensatz erstellt hat.'
    WHERE id=3 AND COALESCE(description,'')='';
UPDATE api_record_meta_type SET description='Der Benutzer (user) hat den Datensatz gelesen. Eintrag je Benutzer.'
    WHERE id=1000 AND COALESCE(description,'')='';
UPDATE api_record_meta_type SET description='Der Benutzer (user) hat das Lesen des Datensatzes bestätigt. Eintrag je Benutzer.'
    WHERE id=1001 AND COALESCE(description,'')='';
UPDATE api_record_meta_type SET description='Letzter bekannter Stand zum Datensatz als JSON in value_text, z. B. die letzten MQTT-Meldungen zu einem Eintrag in api_mqtt_message_bus. Der Aufbau hängt vom Erzeuger ab: Die Beschreibung des Datensatzes (Feld description, falls vorhanden) oder der Tabelle erklärt ihn.'
    WHERE id=2000 AND COALESCE(description,'')='';
call api_proc_create_table_field_instance(52,100, 'id','ID','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(52,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(52,300, 'description','Beschreibung KI','multiline',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(52,400, 'allow_client_write','Clients dürfen schreiben','int',19,'{"disabled": false}', @out_value);
-- computed column of the unique key, not writable: not in the form
call api_proc_create_table_field_instance(53,10000, 'user_key','Benutzer (Schlüssel)','int',1,'{"disabled": true, "hidden": true}', @out_value);
-- only once (NULL): a value set by the administrator stays
UPDATE api_record_meta_type SET allow_client_write=-1 WHERE id=1000 AND allow_client_write IS NULL;
UPDATE api_table SET description='Typen der Zusatzdaten eines Datensatzes (api_record_meta), mit Beschreibung des Inhalts'
    WHERE id=52 AND COALESCE(description,'')='';

-- MCP tool get_record_meta (docs/record-meta.md): insert once, description, action and schemas always on the state of the core
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,output_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('get_record_meta','Liest die Zusatzdaten eines Datensatzes (api_record_meta), z. B. den letzten Stand als JSON (Typ 2000, z. B. letzte MQTT-Meldungen zu einem Eintrag in api_mqtt_message_bus). Jeder Eintrag hat type (Name des Typs), type_description (was der Eintrag enthält), user (leer: allgemein, sonst nur für diesen Benutzer) und den Wert in value_int, value_str oder value_text (JSON steht als Text in value_text). Liefert nur allgemeine und eigene Einträge, höchstens 100 (truncated). Den Datensatz zuerst mit query_records oder get_record finden.','api_record_meta_list',
    '{"type":"object","properties":{"table_alias":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"id":{"type":["string","integer"],"description":"Wert des ID-Felds (id_field aus list_tables) des Datensatzes"}},"required":["table_alias","id"]}',
    '{"type":"object","properties":{"items":{"type":"array","items":{"type":"object","properties":{"id":{"type":"integer"},"type_id":{"type":"integer"},"type":{"type":["string","null"],"description":"Name des Typs"},"type_description":{"type":["string","null"],"description":"Was ein Eintrag dieses Typs enthält"},"user_id":{"type":["integer","null"]},"user":{"type":["string","null"],"description":"leer: allgemeiner Eintrag, sonst Benutzer"},"value_int":{"type":["integer","null"]},"value_str":{"type":["string","null"]},"value_text":{"type":["string","null"],"description":"Langer Text, z. B. JSON"},"created_on":{"type":["string","null"]}}}},"truncated":{"type":"boolean","description":"true: es gibt mehr als die gelieferten Einträge"}},"required":["items","truncated"]}',
    -1,-1,1);
UPDATE api_mcp_tool SET description='Liest die Zusatzdaten eines Datensatzes (api_record_meta), z. B. den letzten Stand als JSON (Typ 2000, z. B. letzte MQTT-Meldungen zu einem Eintrag in api_mqtt_message_bus). Jeder Eintrag hat type (Name des Typs), type_description (was der Eintrag enthält), user (leer: allgemein, sonst nur für diesen Benutzer) und den Wert in value_int, value_str oder value_text (JSON steht als Text in value_text). Liefert nur allgemeine und eigene Einträge, höchstens 100 (truncated). Den Datensatz zuerst mit query_records oder get_record finden.',action='api_record_meta_list',
    input_schema='{"type":"object","properties":{"table_alias":{"type":"string","description":"Technischer Tabellenname (table) aus list_tables"},"id":{"type":["string","integer"],"description":"Wert des ID-Felds (id_field aus list_tables) des Datensatzes"}},"required":["table_alias","id"]}',
    output_schema='{"type":"object","properties":{"items":{"type":"array","items":{"type":"object","properties":{"id":{"type":"integer"},"type_id":{"type":"integer"},"type":{"type":["string","null"],"description":"Name des Typs"},"type_description":{"type":["string","null"],"description":"Was ein Eintrag dieses Typs enthält"},"user_id":{"type":["integer","null"]},"user":{"type":["string","null"],"description":"leer: allgemeiner Eintrag, sonst Benutzer"},"value_int":{"type":["integer","null"]},"value_str":{"type":["string","null"]},"value_text":{"type":["string","null"],"description":"Langer Text, z. B. JSON"},"created_on":{"type":["string","null"]}}}},"truncated":{"type":"boolean","description":"true: es gibt mehr als die gelieferten Einträge"}},"required":["items","truncated"]}',
    is_read_only=-1
    WHERE name='get_record_meta' AND solution_id=1;

-- Example: action api_table_action_demo as inline code (returns its input) and table action 'echo' on api_user.
-- Inserted once, later changes to the code stay.
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,inline_code,solution_id)
    SELECT 'api_exec_inline_code','api_table_action_demo','execute','before',
'# Beispiel einer Tabellenaktion (docs/table-actions.md): gibt die Eingabe zurück.
# table_alias und id setzt api_table_action_execute, der Rest kommt aus
# api_table_action.input und dem input des Aufrufers.
input=params["input"]
table_alias=input.get("table_alias")
record_id=input.get("id")

params["output"]["message"]="Tabellenaktion für {} {}".format(table_alias, record_id)
params["output"]["input"]=dict(input)
params["output"]["username"]=context.get_username()
',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_table_action_demo' AND event='execute');
INSERT IGNORE INTO api_table_action(table_id,name,label,description,action,input,permission,accept_client_data,position,solution_id)
    VALUES (2,'echo','Echo-Test','Beispiel: liefert die Eingabe der Aktion und den angemeldeten Benutzer zurück','api_table_action_demo','{"example": true}','read',-1,100,1);

-- ------------------------------------------------------------------ Notifications (docs/notification.md)
-- administrators only (no group permissions)
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (64,'Benachrichtigungen Status','api_notification_status','api_notification_status','id','string','name',0);
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (65,'Benachrichtigungen Versandwege','api_notification_channel','api_notification_channel','id','string','name',0);
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (66,'Benachrichtigungen','api_notification','api_notification','id','int','message',0);
UPDATE api_table SET description='Status einer Benachrichtigung: new, sent, failed'
    WHERE id=64 AND COALESCE(description,'')='';
UPDATE api_table SET description='Versandwege der Benachrichtigungen (api_notification.channel_id), je Weg ein Plugin, das nur seine Meldungen verschickt'
    WHERE id=65 AND COALESCE(description,'')='';
UPDATE api_table SET description='Warteschlange der Benachrichtigungen: das Plugin des Versandwegs (channel_id) verschickt offene Meldungen jede Minute und setzt status_id, attempts, last_error und sent_on. Herkunft und Zusatzdaten stehen in api_record_meta'
    WHERE id=66 AND COALESCE(description,'')='';

call api_proc_create_table_field_instance(64,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(64,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);

call api_proc_create_table_field_instance(65,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(65,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(65,300, 'description','Beschreibung KI','multiline',18,'{"disabled": false}', @out_value);

call api_proc_create_table_field_instance(66,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(66,200, 'message','Meldung','multiline',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(66,300, 'channel_id','Versandweg','string',2,'{"disabled": false, "default": "nc_talk"}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_notification_channel', referenced_table_id=65, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(66,400, 'status_id','Status','string',2,'{"disabled": false, "default": "new"}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_notification_status', referenced_table_id=64, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(66,500, 'attempts','Versuche','int',14,'{"disabled": false, "default": 0}', @out_value);
call api_proc_create_table_field_instance(66,600, 'last_error','Letzter Fehler','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(66,700, 'sent_on','Gesendet am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(66,800, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('notification.nc_talk.url','','Nextcloud Talk: Adresse der Nextcloud, z. B. https://cloud.example.org',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('notification.nc_talk.username','','Nextcloud Talk: Benutzer',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('notification.nc_talk.app_password','','Nextcloud Talk: App-Passwort (nur für Administratoren lesbar)',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('notification.nc_talk.room_token','','Nextcloud Talk: Token des Raums (https://<host>/call/<token>)',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('notification.nc_talk.max_attempts','5','Nextcloud Talk: Versuche je Meldung',1);

-- every minute in its own thread; is_single_instance: no second run while one is still running
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,run_async,is_single_instance,solution_id)
    SELECT 'api_notification_nc_talk','$timer_every_minute','execute','after',-1,-1,1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='$timer_every_minute' AND event='execute' AND plugin_module_name='api_notification_nc_talk');

-- ------------------------------------------------------------------ AI agents (docs/ai-agent.md, 4.8 and 4.9.0)
-- write access for administrators only (no group permissions)
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (61,'KI-Agenten','api_ai_agent','api_ai_agent','id','int','name',-1);
UPDATE api_table SET description='KI-Agenten: Auftrag in natürlicher Sprache, den das Sprachmodell mit freigegebenen Tools (api_mcp_tool) abarbeitet. Start über die Aktion api_ai_agent_execute oder einen Zeitplan'
    WHERE id=61 AND (description IS NULL OR description='');
INSERT IGNORE INTO api_table(id,name,alias,table_name,id_field_name,id_field_type,desc_field_name,enable_audit_log)
    VALUES (62,'KI-Agenten Tools','api_ai_agent_tool','api_ai_agent_tool','id','int','id',-1);
UPDATE api_table SET description='Zusätzliche Tools eines KI-Agenten (neben den automatischen Tools mit is_agent_default)'
    WHERE id=62 AND (description IS NULL OR description='');

call api_proc_create_table_field_instance(61,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(61,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(61,300, 'description','Beschreibung','multiline',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(61,400, 'prompt','Auftrag','string',101,'{"disabled": false, "mode":"ace/mode/markdown"}', @out_value);
call api_proc_create_table_field_instance(61,500, 'context','Kontextdateien (db:/fs:, je Zeile)','multiline',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(61,600, 'max_steps','Höchstzahl Runden','int',14,'{"disabled": false, "default": 10}', @out_value);
call api_proc_create_table_field_instance(61,700, 'allow_write','Automatische Schreibtools','int',19,'{"disabled": false, "default": 0}', @out_value);
call api_proc_create_table_field_instance(61,800, 'is_action','Als Aktion aufrufbar','int',19,'{"disabled": false, "default": -1}', @out_value);
call api_proc_create_table_field_instance(61,900, 'owner_id','Besitzer','int',2,'{"disabled": true}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_user', referenced_table_id=2, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(61,1000, 'is_enabled','Aktiv','int',19,'{"disabled": false, "default": -1}', @out_value);
call api_proc_create_table_field_instance(61,1100, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(61,1200, 'last_status','Letzter Lauf: Status','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(61,1300, 'last_answer_on','Letzter Lauf: Ende','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(61,1400, 'last_answer','Letzter Lauf: Antwort','multiline',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(61,1500, 'last_process_id','Letzter Lauf: Prozess-ID','string',1,'{"disabled": true}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;

call api_proc_create_table_field_instance(62,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(62,200, 'agent_id','Agent','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_ai_agent', referenced_table_id=61, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(62,300, 'tool_id','Tool','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_mcp_tool', referenced_table_id=55, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(62,400, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;

-- settings of the agents: only if missing, existing values stay
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.context_file','fs:CLAUDE.md','Kontextdatei für alle KI-Agenten (db: oder fs:), leer = keine',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.max_run_sec','600','Gesamtlimit eines KI-Agenten-Laufs in Sekunden',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.max_retries','2','Wiederholungen eines Modellaufrufs bei Timeout oder Überlastung (KI-Agenten)',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.max_tool_result_bytes','20000','Größte Länge eines Tool-Ergebnisses für das Modell, Rest wird gekürzt',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.min_schedule_minutes','5','Mindestabstand eines Zeitplans für KI-Agenten in Minuten',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id)
    VALUES ('ai.sync_budget_sec','40','Zeitbudget von api_ai_agent_ask in Sekunden, deutlich unter harakiri',1);

-- api_event_handler has no unique key: insert only once
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,run_async,run_queue,run_as_caller,solution_id)
    SELECT 'api_ai_agent','api_ai_agent_execute','execute','before',-1,-1,-1,1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_ai_agent_execute' AND event='execute' AND plugin_module_name='api_ai_agent');
-- api_ai_agent_ask: the same plugin, synchronous with time budget ai.sync_budget_sec
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,run_async,run_queue,run_as_caller,solution_id)
    SELECT 'api_ai_agent','api_ai_agent_ask','execute','before',0,0,0,1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_ai_agent_ask' AND event='execute' AND plugin_module_name='api_ai_agent');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_ai_agent_validate','api_ai_agent','insert','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_ai_agent' AND event='insert' AND plugin_module_name='api_ai_agent_validate');
INSERT INTO api_event_handler(plugin_module_name,publisher,event,type,solution_id)
    SELECT 'api_ai_agent_validate','api_ai_agent','update','before',1 FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM api_event_handler WHERE publisher='api_ai_agent' AND event='update' AND plugin_module_name='api_ai_agent_validate');

-- agents as MCP tool: starts a run, the result comes with api_process_get_result
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('api_ai_agent_execute',
    'Startet einen KI-Agenten der restapi im Hintergrund. agent: Name aus api_ai_agent, question: optionale Frage oder Zusatzauftrag. Liefert die process_id, die Antwort steht danach in output.answer.',
    'api_ai_agent_execute',
    '{"type":"object","properties":{"agent":{"type":"string","description":"Name des Agenten (api_ai_agent.name)"},"question":{"type":"string","description":"Frage oder Zusatzauftrag an den Agenten"}},"required":["agent"]}',
    0,0,1);
INSERT IGNORE INTO api_mcp_tool(name,description,action,input_schema,is_read_only,is_agent_default,solution_id)
    VALUES ('api_ai_agent_ask',
    'Fragt einen KI-Agenten der restapi und wartet auf die Antwort (output.answer). Nur für schnelle Agenten: Ist der Agent nicht innerhalb von ai.sync_budget_sec Sekunden fertig, endet der Aufruf mit einem Fehler, dann api_ai_agent_execute verwenden. agent: Name aus api_ai_agent, question: optionale Frage oder Zusatzauftrag.',
    'api_ai_agent_ask',
    '{"type":"object","properties":{"agent":{"type":"string","description":"Name des Agenten (api_ai_agent.name)"},"question":{"type":"string","description":"Frage oder Zusatzauftrag an den Agenten"}},"required":["agent"]}',
    0,0,1);

-- Stand der Module über den MCP-Server lesbar (nur lesen)
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_read) VALUES (101,25,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_read) VALUES (101,56,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id,mode_read) VALUES (101,57,-1);

/* Bugfixing */
UPDATE api_table SET id_field_type='string' WHERE id_field_type='String';
UPDATE api_table SET id_field_type='int' WHERE id_field_type='Int';
UPDATE api_table set name=alias WHERE name IS NULL OR name='';
/* */

INSERT IGNORE INTO api_group_rec_permission_type(id,name) VALUES (1, 'Permanent');
INSERT IGNORE INTO api_group_rec_permission_type(id,name) VALUES (2, 'Share');

INSERT IGNORE INTO api_user (id,username,password,disabled,is_admin) VALUES (1,'root','password',0,-1);
INSERT IGNORE INTO api_user (id,username,password,disabled,is_admin) VALUES (99,'system','password',0,-1);
INSERT IGNORE INTO api_user (id,username,password) VALUES (100,'guest','password');

-- example agent and schedule, both inactive (docs/plugins.md, "KI-Agenten"):
-- reads failed runs of the last 24 hours from api_process_log, read only.
-- Fixed ids, INSERT IGNORE: changes made in the UI are kept.
INSERT IGNORE INTO api_ai_agent(id,name,description,prompt,context,max_steps,allow_write,is_action,owner_id,is_enabled,solution_id)
    VALUES (1,'example_process_errors',
    'Beispiel: fasst die fehlgeschlagenen Läufe der letzten 24 Stunden aus api_process_log zusammen (nur lesend)',
    '# Fehlgeschlagene Läufe

Du prüfst das Prozessprotokoll der restapi (Tabelle api_process_log). Du arbeitest nur lesend.

1. Lies mit query_records (filter_type and, limit 20) die Einträge mit status_id ab 20
   (Operator geq, Wert 20: Fehler und Timeout), die in den letzten 24 Stunden angelegt
   wurden (created_on, Operator lastXhours, Wert 24).
   Felder: id, created_on, status_id, event_handler_id, public_error_text, error_text.
2. Fasse gleiche Fehler zusammen: gleicher Eventhandler (__event_handler_id@name) und
   gleicher Fehlertext zählen als ein Fehler.

Antworte auf Deutsch als kurze Liste: je Fehler der Eventhandler, wie oft er auftrat, der
letzte Zeitpunkt und der Fehlertext in einem Satz. Gibt es keine Einträge, antworte nur
„Keine fehlgeschlagenen Läufe in den letzten 24 Stunden.“ Waren es 20 Einträge, weise darauf
hin, dass es mehr sein können. Erfinde keine Werte; wenn eine Abfrage fehlschlägt, sag das.',
    NULL,4,0,-1,1,0,1);
INSERT IGNORE INTO api_schedule(id,name,cron,action,input,owner_id,is_enabled,solution_id)
    VALUES (1,'Beispiel: fehlgeschlagene Läufe täglich','45 6 * * *','api_ai_agent_execute',
    '{"agent": "example_process_errors"}',1,0,1);

INSERT IGNORE INTO api_group (id,groupname,is_admin) VALUES (1,'sysadmin',-1);
INSERT IGNORE INTO api_group (id,groupname,is_admin) VALUES (80,'activity',0);
INSERT IGNORE INTO api_group (id,groupname,is_admin) VALUES (99,'base',0);
INSERT IGNORE INTO api_group (id,groupname,is_admin) VALUES (100,'guest',0);

INSERT IGNORE INTO api_user_group (user_id,group_id) VALUES (100,100);
INSERT IGNORE INTO api_user_group (user_id,group_id) VALUES (1,1);
INSERT IGNORE INTO api_user_group (user_id,group_id) VALUES (1,100);

INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (100,1,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (100,8,-1);

INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (99,15,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (99,16,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (99,17,-1);


INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (80,41,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (80,42,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (80,43,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read, mode_update, mode_create, mode_delete) VALUES (80,44,-1,-1,-1,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (80,45,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read, mode_update) VALUES (80,46,-1,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read) VALUES (80,47,-1);
INSERT IGNORE INTO api_group_permission (group_id,table_id, mode_read, mode_create) VALUES (80,20,-1,-1);


INSERT IGNORE INTO api_email_mailbox_type (id, name) VALUES ('IMAP','Only inbound (IMAP)');
INSERT IGNORE INTO api_email_mailbox_type (id, name) VALUES ('SMTP','Only outbound (SMTP)');
INSERT IGNORE INTO api_email_mailbox_type (id, name) VALUES ('IMAP+SMTP','Inpund and outbound (IMAP+SMTP)');

INSERT IGNORE INTO api_activity_effort_unit (id,name,minutes) VALUES ('day','Tage',3600);
INSERT IGNORE INTO api_activity_effort_unit (id,name,minutes) VALUES ('hour','Stunden',60);
INSERT IGNORE INTO api_activity_effort_unit (id,name,minutes) VALUES ('minute','Minuten',1);

UPDATE api_activity_effort_unit SET minutes=3600 WHERE id='day' AND minutes=1;
UPDATE api_activity_effort_unit SET minutes=60 WHERE id='hour' AND minutes=1;

UPDATE api_activity SET planned_effort_minutes=planned_effort*3600 WHERE planned_effort_minutes=0 AND effort_unit_id='day';
UPDATE api_activity SET planned_effort_minutes=planned_effort*60 WHERE planned_effort_minutes=0 AND effort_unit_id='hour';
UPDATE api_activity SET planned_effort_minutes=planned_effort*1 WHERE planned_effort_minutes=0 AND effort_unit_id='minute';


INSERT IGNORE INTO api_group_rec_permission(type_id, group_id, table_id, record_id_int, mode_read) VALUES(
   1, 80,20, 4, -1);


/* Währung */
call api_proc_create_table_field_instance(48,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(48,200, 'iso_code','Code (ISO)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(48,300, 'numeric_code','Code (Numerisch)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(48,400, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(48,500, 'symbol','Symbol','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(48,600, 'exchange_rate','Kurs','decimal',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(48,700, 'created_on','Erstellt am','datetime',5,'{"disabled": true}', @out_value);

/* EMail Mailbox */
call api_proc_create_table_field_instance(33,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,300, 'type_id','Type','string',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,400, 'username','Username','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,500, 'password','Passwort','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,600, 'imap_server','IMAP Server','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,700, 'imap_folder','IMAP Ordner','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,800, 'imap_imported_folder','IMAP Ordner (Archiv)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,900, 'imap_error_folder','IMAP Ordner (Fehler)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,1000, 'imap_delete','Nach IMAP Import E-Mail löschen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,1100, 'imap_port','IMAP Port','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,1200, 'smtp_server','SMTP Server','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,1300, 'smtp_port','SMTP Port','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(33,1400, 'is_enabled','Enabled','int',19,'{"disabled": false}', @out_value);


/* email */
call api_proc_create_table_field_instance(35,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(35,200, 'mailbox_id','Konto','string',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(35,300, 'subject','Titel','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(35,400, 'message_from','Von','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(35,600, 'body','Mail','string',100,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(35,700, 'created_on','Erstellt am','datetime',5,'{"disabled": true}', @out_value);

call api_proc_create_table_field_instance(35,800, '_documents','Dokumente','string',201,'{"relation_type": "complex"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='api_file',
        referenced_table_id=20,referenced_field_name='email_id', is_lookup=0
    WHERE id=@out_value;

call api_proc_create_table_field_instance(35,900, '_header','Header','string',200,'{"columns": "id,header_key,header_value"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='api_email_header',
        referenced_table_id=37,referenced_field_name='email_id', is_lookup=0
    WHERE id=@out_value;

call api_proc_create_table_field_instance(35,1000, '_parts','Parts','string',200,'{"columns": "id,content_type"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='api_email_part',
        referenced_table_id=37,referenced_field_name='email_id', is_lookup=0
    WHERE id=@out_value;


call api_proc_create_table_field_instance(35,2000, 'message_id','Nachrichten ID','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(35,2100, 'message_uid','UID (IMAP Server)','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(35,2200, 'folder','Ordner','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(35,2300, 'content_type','Content Typ','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(35,2400, 'spam_level','Spam Level','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(35,2500, 'message_to','An','string',1,'{"disabled": false}', @out_value);


/* mqtt_message_bus */
call api_proc_create_table_field_instance(32,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(32,200, 'topic','Topic','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(32,300, 'regex','Regex (Topic)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(32,400, 'alias','Alias','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(32,500, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(32,600, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(32,450, 'broker_id','Broker','string',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_mqtt_broker', referenced_table_id=58, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(32,460, 'payload_regex','Inhalt (Regex, leer: alle)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(32,470, 'description','Beschreibung KI','multiline',18,'{"disabled": false}', @out_value);


/* api_user_group */
call api_proc_create_table_field_instance(4,100, 'id','ID','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(4,200, 'user_id','Benutzer','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(4,300, 'group_id','Gruppe','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(4,400, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);

/* api_process_log */
call api_proc_create_table_field_instance(23,100, 'id','ID','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,200, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,300, 'status_id','Status','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,400, 'status_info','Status Info','string',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,500, 'error_text','Fehler Text','string',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,600, 'response_code','Antwort Code','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,700, 'request_msg','Request','string',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,800, 'response_on','Response um','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,900, 'response_msg','Response','int',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1000, 'config','Configuration','int',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1100, 'output_msg','Ergebnis','string',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1200, 'public_error_text','Fehlertext für Aufrufer','string',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1300, 'user_id','Aufrufer','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1400, 'ai_transcript','KI-Verlauf','string',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1100, 'event_handler_id','Event','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1200, 'run_async', 'Asynchron','int' ,19,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1300, 'retries','Wiederholungen','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(23,1400, 'last_retry_on','Letzte Wiederholung um','int',9,'{"disabled": true}', @out_value);

/* setting */
call api_proc_create_table_field_instance(21,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(21,200, 'setting','Einstellung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(21,300, 'value','Wert','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(21,400, 'description','Beschreibung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(21,500, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);

/* api_data_formatter_type */
call api_proc_create_table_field_instance(29,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(29,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(29,300, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* api_data_formatter */
call api_proc_create_table_field_instance(30,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(30,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(30,300, 'table_id','Tabelle','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(30,300, 'type_id','Typ','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(30,400, 'mime_type','Mime Typ','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(30,410, 'template_file','Jinja Templatefile','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(30,500, 'template_header','Kopf Bereich','string',101,'{"disabled": false, "mode":"ace/mode/text"}', @out_value);
call api_proc_create_table_field_instance(30,600, 'template_line','Daten Bereich','string',101,'{"disabled": false, "mode":"ace/mode/text"}', @out_value);
call api_proc_create_table_field_instance(30,700, 'template_footer','Fuss Bereich','string',101,'{"disabled": false, "mode":"ace/mode/text"}', @out_value);
call api_proc_create_table_field_instance(30,710, 'line_separator','Datensatz Trenner','string',20,
    '{"disabled": false, "listitems":";Kein|@n;New Line(Unix)|@r@n;New Line (Windows)"}', @out_value);
call api_proc_create_table_field_instance(30,720, 'file_name','Dateiname','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(30,730, 'content_disposition','CONTENT_DISPOSITION','string',20,
    '{"disabled": false, "listitems":"inline;inline|attachment;attachment"}', @out_value);
call api_proc_create_table_field_instance(30,750, 'page_mode','Page mode for base tamplates','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(30,800, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(30,900, 'provider_id','Besitzer','string',2,'{"disabled": false}', @out_value);


/* api_event_handler */
call api_proc_create_table_field_instance(9,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(9,200, 'plugin_module_name','Module','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,300, 'publisher','Publisher','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,400, 'event','Ereignis','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,500, 'type','Typ','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,600, 'sorting','Reihenfolge','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,700, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(9,800, 'run_async','Asynchron','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,900, 'run_queue','Queue','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,950, 'run_as_caller','Als Aufrufer ausführen','int',19,'{"disabled": false}', @out_value);

call api_proc_create_table_field_instance(9,910, 'status_id','Single Instanz Status','string',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,920, 'is_single_instance','Single Instanz','int',19,'{"disabled": false}', @out_value);

call api_proc_create_table_field_instance(9,1000, 'is_enabled','Aktiv','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,1100, 'config','Configuration','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(9,1100, 'inline_code','Inline Code','string',101,'{"disabled": false, "mode":"ace/mode/python"}', @out_value);

/* user */
call api_proc_create_table_field_instance(2,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(2,200, 'username','Username','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(2,300, 'password','Password','string',11,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(2,400, 'disabled','Disabled','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(2,500, 'is_admin','Admin?','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(2,600, 'solution_id','Solution','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(2,600, '_sessions','Sitzungen','string',200,'{"columns": "id,__user_id@name,last_access_on"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='api_session',
        referenced_table_id=7,referenced_field_name='user_id', is_lookup=0
    WHERE id=@out_value;

call api_proc_create_table_field_instance(2,600, '_groups','Sicherheitsgruppen','string',200,'{"columns":"id,__group_id@name"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='api_user_group',
        referenced_table_id=4,referenced_field_name='user_id', is_lookup=0
    WHERE id=@out_value;

/* dummy */
call api_proc_create_table_field_instance(1,10, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(1,20, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(1,30, 'Port','Port','int',14,'{"disabled": false}', @out_value);

/* dummy_alias */
call api_proc_create_table_field_instance(999,10, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(999,20, 'name','Name','string',1,'{"disabled": false}', @out_value);

/* api_table */
call api_proc_create_table_field_instance(10,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(10,200, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,200, 'description','Beschreibung für KI','string',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,300, 'alias','API Tabellenname (Alias)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,400, 'table_name','SQL Tablename','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,500, 'id_field_name','Feldname unique Key','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,600, 'id_field_type','Datentyp unique key','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,700, 'desc_field_name','Beschreibungs Feldname','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,800, 'enable_audit_log','Audit Log','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,900, 'enable_record_permission','Datensatzsicherheit','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,950, 'enable_dms','Dokumenten anhängen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(10,1000, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
/* 
nur bei der Tabelle 10 muss die sys_row_id einmalig angelegt werden. 
Ansonsten werfen die meta tools einen Fehler. Die sys_row_id Felder für die übrigen Tabellen werden automatisch erzeugt 
*/
call api_proc_create_table_field_instance(10,1100, 'sys_row_id','Row ID','string',1,'{"disabled": true}', @out_value);



/* api_table_field */
call api_proc_create_table_field_instance(13,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(13,200, 'pos','Position','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,300, 'table_id','Tabellen ID','int',2,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(13,400, 'label','Bezeichnung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,500, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,510, 'field_name','Feldname','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,520, 'is_primary_key','Primärschlüssel','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,600, 'is_lookup','Lookup?','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,610, 'lookup_function_id','Lookup Funktion','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,700, 'type_id','Type','int',2,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(13,800, 'size','Größe','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(13,850, 'is_read_only','Nur lesen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,900, 'allow_null','Null Werte?','int',19,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(13,1000, 'default_value','Default','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(13,1100, 'referenced_table_name','Ref. Tabelle (Name)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,1200, 'referenced_table_id','Ref. Tabelle (ID)','int',2,'{"disabled": false}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_table', referenced_table_id=10, referenced_field_name='table_name', is_lookup=-1 WHERE id=@out_value;
call api_proc_create_table_field_instance(13,1300, 'referenced_field_name','Ref. ID Feldname','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,1310, 'referenced_value_field_name','Ref. Value Feldname (für lookup function)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,1400, 'control_id','Control','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,1500, 'control_config','Konfiguration','string',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,1510, 'formatter','Formatierung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,1600, 'provider_id','Provider','string',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(13,1600, 'is_virtual','Virtuelles Feld','int',19,'{"disabled": false}', @out_value);

/* api_table_field_lookup_function */
call api_proc_create_table_field_instance(49,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(49,200, 'name','Name','string',1,'{"disabled": false}', @out_value);


/* session */
call api_proc_create_table_field_instance(7,100, 'id','ID','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(7,200, 'user_id','Benutzer','int',2,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(7,300, 'session_values','Werte','string',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(7,400, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(7,500, 'last_access_on','Letzter Zugriff','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(7,600, 'disabled','Disabled','int',19,'{"disabled": false}', @out_value);

/* api_portal_content */
call api_proc_create_table_field_instance(19,100, 'id','ID','int',14,'{"disabled": true, "insert": {"disabled":false}}', @out_value);
call api_proc_create_table_field_instance(19,200, 'portal_id','Portal','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,300, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,400, 'title','Titel','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,600, 'type_id','Typ','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,700, 'content','Inhalt','string',18,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,800, 'is_active','Aktiviert','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,900, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,1000, 'file_path','Bild Pfad','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(19,1100, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* api_table_view */
call api_proc_create_table_field_instance(12,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(12,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(12,300, 'type_id','Type','string',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(12,400, 'table_id','Tabelle','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(12,500, 'id_field_name','ID Feld Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(12,600, 'fetch_xml','FetchXML','string',101,'{"disabled": false,"mode":"ace/mode/xml"}', @out_value);
call api_proc_create_table_field_instance(12,700, 'columns','Spalten','string',101,'{"disabled": false,"mode":"ace/mode/json"}', @out_value);
call api_proc_create_table_field_instance(12,800, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);

/* api_portal */
call api_proc_create_table_field_instance(8,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(8,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(8,300, 'template','Template','string',101,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(8,400, 'solution_id','Lösung','int',2,'{"disabled": false, "mode":"ace/mode/html"}', @out_value);
UPDATE api_table_field SET referenced_table_name='api_solution', referenced_table_id=25, referenced_field_name='id', is_lookup=-1 WHERE id=@out_value;

/* api_user_apikey */
call api_proc_create_table_field_instance(31,100, 'id','ID','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(31,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(31,300, 'user_id','Benutzer','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(31,400, 'disabled','Deaktiviert','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(31,500, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* api_group_permission */
call api_proc_create_table_field_instance(5,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(5,200, 'group_id','Benutzer Gruppe','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(5,300, 'table_id','Tabelle','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(5,400, 'mode_read','Lesen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(5,500, 'mode_create','Erstellen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(5,600, 'mode_update','Ändern','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(5,700, 'mode_delete','Löschen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(5,800, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);

/* api_group */
call api_proc_create_table_field_instance(3,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(3,200, 'groupname','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(3,300, 'is_admin','Admin?','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(3,400, 'solution_id','Lösung','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(3,500, '_permissions','Berechtigungen','int',200,'{"columns":"id,mode_read,mode_create,mode_update,mode_delete,__table_id@name"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='api_group_permission',
        referenced_table_id=5,referenced_field_name='group_id', is_lookup=0
    WHERE id=@out_value;

/* api_file */
call api_proc_create_table_field_instance(20,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,200, 'name','Name','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,300, 'size','Size','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,400, 'mime_type','Mime Type','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,500, 'path','Pfad','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,600, 'path_hash','Hash (Pfad)','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,700, 'description','Beschreibung','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(20,800, 'text','Text file (raw)','string',101,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(20,900, 'file','Binary file (BASE64)','string',18,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,1000, 'email_id','Verknüpfte EMail','int',2,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(20,1100, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);


/* api_group_rec_permission */
call api_proc_create_table_field_instance(40,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(40,200, 'type_id','Type','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,300, 'group_id','Benutzer Gruppe','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,400, 'table_id','Tabelle','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,500, 'record_id_str','Datensatz ID (String)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,600, 'record_id_int','Datensatz ID (Integer)','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,700, 'mode_read','Lesen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,800, 'mode_update','Ändern','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,900, 'mode_delete','Löschen','int',19,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(40,1000, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* api_activity */
call api_proc_create_table_field_instance(44,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(44,200, 'subject','Überschrift','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,300, 'msg_text','Text','string',100,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,400, 'due_date','Fällig am','datetime',9,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,500, 'planned_effort','Gep. Aufwand','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,600, 'actual_effort','Tat. Aufwand','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(44,700, 'effort_unit_id','Einheit','string',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,800, 'type_id','Type','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,900, 'status_id','Status','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,1000, 'board_id','Board','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,1100, 'lane_id','Lane','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(44,1120, 'tag','Etikett','string',1,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(44,1200, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(44,1300, 'due_date_color','Fällig am (Ampel)','string',1,'{"disabled": true}', @out_value);
UPDATE api_table_field
    set field_name='due_date', formatter='due_date_color', is_read_only=-1 WHERE id=@out_value;

call api_proc_create_table_field_instance(44,10000, '_documents','Dokumente','string',201,'{"relation_type": "complex"}', @out_value);
UPDATE api_table_field
    SET is_virtual=-1, field_name='id',referenced_table_name='api_file',
        referenced_table_id=20,referenced_field_name='email_id', is_lookup=0
    WHERE id=@out_value;



/* api_record_reference */
call api_proc_create_table_field_instance(46,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(46,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(46,300, 'table_id','Tabelle','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(46,400, 'record_id','Datensatz','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(46,500, 'record_id_str','Datensatz (String)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(46,600, 'ref_table_id','Ref. Tabelle','int',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(46,700, 'ref_record_id','Ref. Datensatz','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(46,800, 'ref_record_id_str','Ref. Datensatz (String)','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(46,900, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* api_activity_board */
call api_proc_create_table_field_instance(43,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(43,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(43,300, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* api_activity_lane */
call api_proc_create_table_field_instance(45,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(45,200, 'name','Name','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(45,300, 'board_id','Board','string',2,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(45,300, 'position','Position','int',14,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(45,400, 'created_on','Erstellt am','datetime',9,'{"disabled": true}', @out_value);

/* api_table_field_lookup_functions */
call api_proc_create_table_field_instance(49,100, 'id','ID','int',14,'{"disabled": true}', @out_value);
call api_proc_create_table_field_instance(49,100, 'name','Name','int',1,'{"disabled": false}', @out_value);


INSERT IGNORE INTO api_event_handler_status (id, name, is_running, is_waiting) VALUES ('WAITING', 'warte',0,-1);
INSERT IGNORE INTO api_event_handler_status (id, name, is_running, is_waiting) VALUES ('RUNNING', 'running',-1,0);

INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type) VALUES (1,'plugin_test','dummy','insert','before');
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type) VALUES (2,'plugin_test','dummy','insert','after');
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type) VALUES (3,'plugin_test','dummy','update','before');
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type) VALUES (4,'plugin_test','dummy','update','after');
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async) VALUES (5,'api_http_endpoint','dummy','insert','after',-1);
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async) VALUES (6,'api_http_endpoint','dummy','update','after',-1);
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async) VALUES (7,'api_clear_log','$timer_every_ten_minutes','execute','after',0);
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async) VALUES (8,'api_clear_session','$timer_every_hour','execute','after',0);
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type) VALUES (9,'api_user_set_apikey','api_user_apikey','insert','before');
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async,config) VALUES (10,'api_mqtt_endpoint','dummy','update','after',-1,'{"filter": "[\'id\', \'name\']"}');
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async) VALUES (11,'api_imap_mail','$timer_every_ten_minutes','execute','after',0);
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async) VALUES (12,'api_create_alert','api_create_alert','execute','before',0);
INSERT IGNORE INTO api_event_handler(id,plugin_module_name,publisher,event,type,run_async) VALUES (13,'api_send_ntfy','api_activity','insert','after',-1);



UPDATE api_event_handler SET status_id='WAITING' WHERE status_id IS NULL;

INSERT IGNORE INTO api_process_log_status(id,name) VALUES (0,'Pending');
INSERT IGNORE INTO api_process_log_status(id,name) VALUES (5,'Worker');
INSERT IGNORE INTO api_process_log_status(id,name) VALUES (10,'Success');
INSERT IGNORE INTO api_process_log_status(id,name) VALUES (20,'Error');
INSERT IGNORE INTO api_process_log_status(id,name) VALUES (30,'Timeout');


call api_proc_create_table_field_instance(28,100, 'id','ID','string',1,'{"disabled": false}', @out_value);
call api_proc_create_table_field_instance(28,100, 'name','Bezeichnung','string',1,'{"disabled": false}', @out_value);

-- moved to post_install!!!
--UPDATE api_table_field SET field_name=name WHERE field_name IS NULL;

INSERT IGNORE INTO api_portal(id,name,solution_id) VALUES ('default', 'default',1);
UPDATE api_portal SET template='<!DOCTYPE HTML5>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="language" content="deutsch, de" />
<meta name="robots" content="index, follow" />
<meta name="author" content="dk9mbs.de" />
<meta http-equiv="expires" content="5" />
<meta name="Keywords" content="" >
<meta name="Description" content="" >
<meta name="viewport" content="width=device-width, initial-scale=1.0">

<title>Demo Portal</title>

<!-- Start Bootstrap -->
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.0.2/dist/css/bootstrap.min.css" rel="stylesheet" integrity="sha384-EVSTQN3/azprG1Anm3QDgpJLIm9Nao0Yz1ztcQTwFspd3yD65VohhpuuCOmLASjC" crossorigin="anonymous">
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.0.1/dist/js/bootstrap.min.js" integrity="sha384-Atwg2Pkwv9vp0ygtn1JAojH0nYbwNJLPhwyoVbhoPwBhjQPR5VtM2+xf0Uwh9KtT" crossorigin="anonymous"></script>
<!-- End Bootstrap -->

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>

</head>
<body>
    <div id="content">
    {{ content }}
    </div>
</body>
</html>' WHERE id='default' AND template IS NULL;


INSERT IGNORE INTO api_portal_host(host,portal_id) VALUES ('subdomain.domain.org','default');

INSERT IGNORE INTO api_portal_content_type(id,name,solution_id) VALUES (1, 'main',1);

UPDATE api_portal_content SET title=name WHERE title='';


/* end portal */


INSERT IGNORE INTO api_table_view_type(id,name,solution_id) VALUES('LISTVIEW','View for listviews',1);
INSERT IGNORE INTO api_table_view_type(id,name,solution_id) VALUES('SELECTVIEW','View for comboboxes',1);


INSERT IGNORE INTO api_ui_app (id, name,description,home_url,solution_id)
VALUES (
1,'Default','System Verwaltungs App','/ui/v1.0/data/view/api_user/default?app_id=1',1);

INSERT IGNORE INTO api_ui_app (id, name,description,home_url,solution_id)
VALUES (
2,'E-Mail','E-mail App','/ui/v1.0/data/view/api_email/default?app_id=2',1);

INSERT IGNORE INTO api_ui_app (id, name,description,home_url,solution_id)
VALUES (
3,'Sicherheit','Sicherheits App','/ui/v1.0/data/view/api_user/default?app_id=3',1);

INSERT IGNORE INTO api_ui_app (id, name,description,home_url,solution_id)
VALUES (
4,'Aktivitäten','Aktivitäten App','/ui/v1.0/data/view/api_activity/default?app_id=4',1);

INSERT IGNORE INTO api_ui_app_nav_item_type (id,solution_id, name) VALUES (1,1, 'Sidebar');
INSERT IGNORE INTO api_ui_app_nav_item_type (id,solution_id, name) VALUES (2,1, 'Navbar');
INSERT IGNORE INTO api_ui_app_nav_item_type (id,solution_id, name) VALUES (3,1, 'Data driven form');
INSERT IGNORE INTO api_ui_app_nav_item_type (id,solution_id, name) VALUES (4,1, 'URL');


DELETE FROM api_ui_app_nav_item WHERE solution_id=1;

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (200,1,'Tabellen','/ui/v1.0/data/view/api_table/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (205,1,'Sichten','/ui/v1.0/data/view/api_table_view/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (210,1,'Daten Formatierungs Type','/ui/v1.0/data/view/api_data_formatter_type/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (220,1,'Daten Formatierungen','/ui/v1.0/data/view/api_data_formatter/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (230,1,'Felder','/ui/v1.0/data/view/api_table_field/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (390,1,'Portals Host','/ui/v1.0/data/view/api_portal_host/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (400,1,'Portale','/ui/v1.0/data/view/api_portal/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (410,1,'Portal Inhalts Typen','/ui/v1.0/data/view/api_portal_content_type/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (420,1,'Portal Inhalte','/ui/v1.0/data/view/api_portal_content/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (700,1,'Dateien','/ui/v1.0/data/view/api_file/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (900,1,'Einstellungen','/ui/v1.0/data/view/api_setting/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1200,1,'Eventhandler','/ui/v1.0/data/view/api_event_handler/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1300,1,'Process Log (nur Fehler)','/ui/v1.0/data/view/api_process_log/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1400,1,'Process Log (alle)','/ui/v1.0/data/view/api_process_log/all',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1600,1,'MQTT Message Bus','/ui/v1.0/data/view/api_mqtt_message_bus/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1610,1,'MQTT Broker','/ui/v1.0/data/view/api_mqtt_broker/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1620,1,'Zeitpläne','/ui/v1.0/data/view/api_schedule/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1630,1,'KI-Agenten','/ui/v1.0/data/view/api_ai_agent/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1640,1,'KI-Agenten Tools','/ui/v1.0/data/view/api_ai_agent_tool/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1650,1,'Tabellenaktionen','/ui/v1.0/data/view/api_table_action/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1660,1,'Benachrichtigungen','/ui/v1.0/data/view/api_notification/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1670,1,'Benachrichtigungen Versandwege','/ui/v1.0/data/view/api_notification_channel/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1700,1,'Datensatzverbindungen','/ui/v1.0/data/view/api_record_reference/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (1800,1,'Währungen','/ui/v1.0/data/view/api_currency/default',1,1);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (2000,2,'E-Mail Postboxen','/ui/v1.0/data/view/api_email_mailbox/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (2010,2,'E-Mails','/ui/v1.0/data/view/api_email/default',1,1);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (3100,3,'Benutzer','/ui/v1.0/data/view/api_user/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (3110,3,'Berechtigungen','/ui/v1.0/data/view/api_group_permission/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (3101,3,'Benutzergruppen','/ui/v1.0/data/view/api_group/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (3111,3,'Freigabe Typen','/ui/v1.0/data/view/api_group_rec_permission_type/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (3120,3,'Datensatz Berechtigungen','/ui/v1.0/data/view/api_group_rec_permission/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (3130,3,'API Keys','/ui/v1.0/data/view/api_user_apikey/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (3140,3,'Sitzungen','/ui/v1.0/data/view/api_session/default',1,1);

INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (4000,4,'Aktivitäten','/ui/v1.0/data/view/api_activity/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (4010,4,'Zeiteinheiten','/ui/v1.0/data/view/api_activity_effort_unit/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (4020,4,'Bords','/ui/v1.0/data/view/api_activity_board/default',1,1);
INSERT IGNORE INTO api_ui_app_nav_item(id, app_id,name,url,type_id,solution_id) VALUES (4030,4,'Lanes','/ui/v1.0/data/view/api_activity_lane/default',1,1);

/*
End APP
*/

INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('core.debug.level','3','Debug Level',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('portal.default_portal','default','Default portal_id',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('datalist.page_size','10','Page Size',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('core.plugin.max_affected_record_ids','1000','Max. affected record ids for plugins',1);

INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('mqtt.username','','MQTT Username',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('mqtt.password','','MQTT Password',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('mqtt.host','','MQTT Host',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('mqtt.port','','MQTT Port',1);

INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('ntfy.url','https://ntfy.sh','NTFY Root URL',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('ntfy.topic','mytopic','NTFY Message Topic',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('ntfy.username','username','NTFY Username',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('ntfy.password','password','NTFY Password',1);

INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('jwt.secret','secret','Json Web Token secret',1);
INSERT IGNORE INTO api_setting(setting,value,description,solution_id) VALUES ('jwt.algorithm','HS256','Json Web Token algorithm',1);


/* MQTT Message Topics */
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias) VALUES (1, 'restapi/sys/ping', '^restapi/sys/ping$', '');
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, solution_id) VALUES (100020001, 'owntracks/+/+', '^owntracks/.*/.*$', '',  10002);
INSERT IGNORE INTO api_mqtt_message_bus (id, topic, regex, alias, solution_id) VALUES (100020002, 'owntracks/+/+/waypoints', '^owntracks/.*/.*/waypoints$', '', 10002);
-- Beschreibung KI: nur füllen, wenn leer, eigene Texte bleiben stehen
UPDATE api_mqtt_message_bus SET description='Ping an die restapi. Nimmt nur das Topic restapi/sys/ping an. Kein Filter auf den Inhalt. Ohne Alias, ein Plugin müsste das Topic selbst als Publisher verwenden, mitgeliefert ist keines.'
    WHERE id=1 AND COALESCE(description,'')='';


/* activities */
INSERT IGNORE INTO api_activity_status (id, name) VALUES (1,'New');
INSERT IGNORE INTO api_activity_status (id, name) VALUES (10,'Open');
INSERT IGNORE INTO api_activity_status (id, name) VALUES (20,'In progress');
INSERT IGNORE INTO api_activity_status (id, name) VALUES (100,'Done');

INSERT IGNORE INTO api_activity_type (id, name) VALUES (1,'Note');
INSERT IGNORE INTO api_activity_type (id, name) VALUES (2,'Task');
INSERT IGNORE INTO api_activity_type (id, name) VALUES (3,'Record note');
INSERT IGNORE INTO api_activity_type (id, name) VALUES (4,'Alert');

INSERT IGNORE INTO api_activity_board (id, name) VALUES (1,'Default');
INSERT IGNORE INTO api_activity_lane (id, board_id, name) VALUES (1,1,'Backlog');


/* Dataviews */
DELETE FROM api_table_view  WHERE solution_id=1;

/*
Views 
*/
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
1,'LISTVIEW','default',1,'id',1,'<restapi type="select">
    <table name="dummy"/>
    <filter type="and">
        <condition field="name" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id"/>
        <field name="name"/>
        <field name="port"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
2,'SELECTVIEW','default',1,'id',1,'<restapi type="select">
    <table name="dummy"/>
    <select>
        <field name="id" alias="id"/>
        <field name="name" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
3,'LISTVIEW','default',7,'id',1,'<restapi type="select">
<table name="api_session" alias="s"/>
<filter type="and">
            <condition field="id" alias="s" value="$$query$$" operator=" like "/>
            <condition field="disabled" alias="s" value="0" operator=" like "/>
        </filter>
        <orderby>
            <field name="last_access_on" alias="s" sort="DESC"/>
        </orderby>
        <joins>
            <join type="inner" table="api_user" alias="u" condition="u.id=s.user_id"/>
        </joins>
        <select>
            <field name="id" table_alias="s"/>
            <field name="username" table_alias="u"/>
            <field name="created_on" table_alias="s"/>
            <field name="last_access_on" table_alias="s"/>
            <field name="disabled" table_alias="s" formatter="boolean"/>
        </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
4,'SELECTVIEW','default',7,'id',1,'<restapi type="select" top=50>
<table name="api_session" alias="s"/>
        <orderby>
            <field name="last_access_on" alias="s" sort="DESC"/>
        </orderby>
        <joins>
            <join type="inner" table="api_user" alias="u" condition="u.id=s.user_id"/>
        </joins>
        <select>
            <field name="id" table_alias="s"/>
            <field name="username" alias="name" table_alias="u"/>
        </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
5,'LISTVIEW','default',2,'id',1,'<restapi type="select">
    <table name="api_user" alias="u"/>
    <filter type="and">
        <condition field="username" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="u"/>
        <field name="username" table_alias="u" alias="name"/>
        <field name="disabled" table_alias="u" formatter="boolean"/>
        <field name="is_admin" table_alias="u" formatter="boolean"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
6,'SELECTVIEW','default',2,'id',1,'<restapi type="select">
    <table name="api_user" alias="u"/>
    <filter type="and">
        <condition field="username" value="%" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="u"/>
        <field name="username" table_alias="u" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
7,'LISTVIEW','default',3,'id',1,'<restapi type="select">
    <table name="api_group" alias="g"/>
    <filter type="and">
        <condition field="groupname" table_alias="g" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="g"/>
        <field name="groupname" table_alias="g"/>
        <field name="is_admin" table_alias="g" formatter="boolean"/>
        <field name="solution_id" table_alias="g"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
8,'SELECTVIEW','default',3,'id',1,'<restapi type="select">
    <table name="api_group" alias="g"/>
    <filter type="and">
        <condition field="groupname" table_alias="g" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="g"/>
        <field name="groupname" table_alias="g" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
9,'LISTVIEW','default',4,'id',1,'<restapi type="select">
    <table name="api_user_group" alias="ug"/>
    <filter type="and">
        <condition field="groupname" alias="g" value="$$query$$" operator=" like "/>
    </filter>
    <joins>
        <join type="inner" table="api_user" alias="u" condition="ug.user_id=u.id"/> 
        <join type="inner" table="api_group" alias="g" condition="ug.group_id=g.id"/> 
    </joins>
    <select>
        <field name="id" table_alias="ug"/>
        <field name="username" table_alias="u"/>
        <field name="groupname" table_alias="g"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
11,'LISTVIEW','default',9,'id',1,'<restapi type="select">
    <table name="api_event_handler" alias="eh"/>
    <filter type="or">
        <condition field="plugin_module_name" table_alias="eh" value="$$query$$" operator=" like "/>
        <condition field="publisher" table_alias="eh" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="eh"/>
        <field name="plugin_module_name" table_alias="eh"/>
        <field name="publisher" table_alias="eh"/>
        <field name="event" table_alias="eh"/>
        <field name="type" table_alias="eh"/>
        <field name="sorting" table_alias="eh"/>
        <field name="solution_id" table_alias="eh"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
12,'LISTVIEW','default',8,'id',1,'<restapi type="select">
    <table name="api_portal" alias="p"/>
    <filter type="or">
        <condition field="name" table_alias="p" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="p"/>
        <field name="name" table_alias="p"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
13,'SELECTVIEW','default',8,'id',1,'<restapi type="select">
    <table name="api_portal" alias="p"/>
    <filter type="or">
        <condition field="name" table_alias="p" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="p" alias="id"/>
        <field name="name" table_alias="p" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
14,'LISTVIEW','default',5,'id',1,'<restapi type="select">
    <table name="api_group_permission" alias="gp"/>
    <filter type="or">
        <condition_X field="groupname" alias="g" value="$$query$$" operator=" like "/>
        <condition field="alias" alias="t" value="$$query$$" operator=" like "/>
        <condition field="table_name" alias="t" value="$$query$$" operator=" like "/>
    </filter>
    <joins>
        <join type="inner" table="api_group" alias="g" condition="gp.group_id=g.id"/>
        <join type="inner" table="api_table" alias="t" condition="gp.table_id=t.id"/>
    </joins>
    <select>
        <field name="id" table_alias="gp"/>
        <field name="alias" table_alias="t" alias="Tablename"/>
        <field name="groupname" table_alias="g" />
        <field name="mode_read" table_alias="gp" formatter="boolean"/>
        <field name="mode_create" table_alias="gp" formatter="boolean"/>
        <field name="mode_update" table_alias="gp" formatter="boolean"/>
        <field name="mode_delete" table_alias="gp" formatter="boolean"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
15,'LISTVIEW','default',10,'id',1,'<restapi type="select">
    <table name="api_table" alias="t"/>
    <filter type="or">
        <condition field="alias" table_alias="t" value="$$query$$" operator=" like "/>
        <condition field="table_name" table_alias="t" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="t"/>
        <field name="alias" table_alias="t"/>
        <field name="table_name" table_alias="t"/>
        <field name="desc_field_name" table_alias="t"/>
        <field name="id_field_name" table_alias="t"/>
        <field name="enable_audit_log" table_alias="t" formatter="boolean"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
16,'SELECTVIEW','default',10,'id',1,'<restapi type="select">
    <table name="api_table" alias="t"/>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="alias" table_alias="t" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
17,'LISTVIEW','default',11,'id',1,'<restapi type="select">
    <table name="api_table_view_type" alias="t"/>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="name" table_alias="t" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
18,'SELECTVIEW','default',11,'id',1,'<restapi type="select">
    <table name="api_table_view_type" alias="t"/>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="name" table_alias="t" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
21,'LISTVIEW','default_old',12,'id',1,'<restapi type="select">
    <table name="api_table_view" alias="tv"/>
        <filter type="or">
        <condition field="table_name" table_alias="t" value="$$query$$" operator=" like "/>
        <condition field="alias" table_alias="t" value="$$query$$" operator=" like "/>
    </filter>
    <joins>
        <join type="inner" table="api_table" alias="t" condition="tv.table_id=t.id"/>
    </joins>
    <select>
        <field name="id" table_alias="tv"/>
        <field name="name" table_alias="tv"/>
        <field name="type_id" table_alias="tv"/>
        <field name="table_name" table_alias="t"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
22,'SELECTVIEW','default',12,'id',1,'<restapi type="select">
    <table name="api_table_view" alias="tv"/>
    <filter type="or">
        <condition field="name" table_alias="tv" value="$$query$$" operator=" like "/>
    </filter>
    <joins>
        <join type="inner" table="api_table" alias="t" condition="tv.table_id=t.id"/>
    </joins>
    <select>
        <field name="id" table_alias="tv" alias="id"/>
        <field name="name" table_alias="tv" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
23,'LISTVIEW','default',18,'id',1,'<restapi type="select">
    <table name="api_portal_content_type" alias="t"/>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="name" table_alias="t" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
24,'SELECTVIEW','default',18,'id',1,'<restapi type="select">
    <table name="api_portal_content_type" alias="t"/>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="name" table_alias="t" alias="name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
25,'LISTVIEW','default',19,'id',1,'<restapi type="select">
    <table name="api_portal_content" alias="t"/>
    <filter type="or">
        <condition field="name" alias="t" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="inner" table="api_portal" alias="p" condition="t.portal_id=p.id"/>
    </joins>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="is_active" table_alias="t" formatter="boolean"/>
        <field name="title" table_alias="t" alias="Titel"/>
        <field name="name" table_alias="t" alias="Name"/>
        <field name="name" table_alias="p" alias="Portal"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
26,'SELECTVIEW','default',19,'id',1,'<restapi type="select">
    <table name="api_portal_content" alias="t"/>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="name" table_alias="t" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
27,'LISTVIEW','default',20,'id',1,'<restapi type="select">
    <table name="api_file" alias="a"/>
    <filter type="or">
        <condition field="name" alias="a" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="a" alias="id"/>
        <field name="name" table_alias="a" alias="Name"/>
    </select>
    <orderby>
        <field name="id" alias="a" sort="DESC"/>
    </orderby>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
28,'SELECTVIEW','default',20,'id',1,'<restapi type="select">
    <table name="api_file" alias="a"/>
    <select>
        <field name="id" table_alias="a" alias="id"/>
        <field name="name" table_alias="a" alias="name"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
29,'LISTVIEW','default',21,'id',1,'<restapi type="select">
    <table name="api_setting" alias="a"/>
    <filter type="or">
        <condition field="setting" alias="a" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="a" alias="id"/>
        <field name="setting" table_alias="a" alias="Setting"/>
        <field name="Value" table_alias="a" alias="Value"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
30,'SELECTVIEW','default',21,'id',1,'<restapi type="select">
    <table name="api_setting" alias="a"/>
    <select>
        <field name="id" table_alias="a" alias="id"/>
        <field name="setting" table_alias="a" alias="Setting"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
31,'LISTVIEW','default',22,'id',1,'<restapi type="select">
    <table name="api_portal_host" alias="ph"/>
    <filter type="or">
        <condition field="host" alias="ph" value="$$query$$" operator=" like "/>
    </filter>
    <select>
        <field name="id" table_alias="ph" alias="id"/>
        <field name="host" table_alias="ph" alias="Host"/>
        <field name="portal_id" table_alias="ph" alias="Portal"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
32,'SELECTVIEW','default',21,'id',1,'<restapi type="select">
    <table name="api_portal_host" alias="ph"/>
    <select>
        <field name="id" table_alias="ph" alias="id"/>
        <field name="host" table_alias="ph" alias="Name"/>
    </select>
</restapi>');




INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
33,'LISTVIEW','default',13,'id',1,'<restapi type="select">
    <table name="api_table_field" alias="f"/>
    <joins>
        <join type="inner" table="api_table" alias="t" condition="t.id=f.table_id"/>
    </joins>
    <filter type="or">
        <condition field="alias" alias="t" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <select>
        <field name="id" table_alias="f" alias="id"/>
        <field name="alias" table_alias="t" alias="Tablealias"/>
        <field name="label" table_alias="f" alias="Label"/>
        <field name="name" table_alias="f" alias="Fieldname"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
34,'LISTVIEW','default',13,'id',1,'<restapi type="select">
    <table name="api_event_handler" alias="e"/>
    <filter type="or">
        <condition field="publisher" alias="e" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <select>
        <field name="id" table_alias="e" alias="id"/>
        <field name="publisher" table_alias="e" alias="Publisher"/>
        <field name="event" table_alias="e" alias="Event"/>
        <field name="type" table_alias="e" alias="Type"/>
    </select>
</restapi>');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
35,'LISTVIEW','active',19,'id',1,'<restapi type="select">
    <table name="api_portal_content" alias="t"/>
    <filter type="and">
        <filter type="or">
            <condition field="name" alias="t" value="$$query$$" operator="$$operator$$"/>
            <condition field="name" alias="t" value="$$query$$" operator="$$operator$$"/>
        </filter>
        <condition field="is_active" alias="t" value="-1" operator="="/>
    </filter>
    <joins>
        <join type="inner" table="api_portal" alias="p" condition="t.portal_id=p.id"/>
    </joins>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="is_active" table_alias="t" alias="Aktiviert" formatter="boolean"/>
        <field name="title" table_alias="t" alias="Titel"/>
        <field name="name" table_alias="t" alias="Name"/>
        <field name="name" table_alias="p" alias="Portal"/>
    </select>
</restapi>');



INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
36,'LISTVIEW','default',23,'id',1,'<restapi type="select">
    <table name="api_process_log" alias="l"/>
    <filter type="and">
        <condition field="plugin_module_name" alias="e" value="$$query$$" operator="$$operator$$"/>
        <condition field="status_id" alias="l" value="10" operator="neq"/>
    </filter>
    <joins>
        <join type="inner" table="api_event_handler" alias="e" condition="l.event_handler_id=e.id"/>
        <join type="inner" table="api_process_log_status" alias="s" condition="l.status_id=s.id"/>
    </joins>
    <select>
        <field name="id" table_alias="l" alias="id"/>
        <field name="created_on" table_alias="l" alias="Created"/>
        <field name="name" table_alias="s" alias="Status"/>
        <field name="status_info" table_alias="l" alias="Info"/>
        <field name="error_text" table_alias="l" alias="Error"/>
        <field name="plugin_module_name" table_alias="e" alias="Module"/>
    </select>
    <orderby>
        <field name="created_on" alias="l" sort="DESC"/>
    </orderby>
</restapi>');



INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
37,'LISTVIEW','default',29,'id',1,'<restapi type="select">
    <table name="api_data_formatter_type" alias="t"/>
    <filter type="or">
        <condition field="name" alias="t" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <select>
        <field name="id" table_alias="t" alias="id"/>
        <field name="name" table_alias="t" alias="Name"/>
    </select>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
38,'LISTVIEW','default',30,'id',1,'<restapi type="select">
    <table name="api_data_formatter" alias="f"/>
    <filter type="or">
        <condition field="name" alias="f" value="$$query$$" operator="$$operator$$"/>
    </filter>
</restapi>', '{"__table_id@name": {},"name": {},"alias": {},"__type_id@name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml) VALUES (
100,'LISTVIEW','all',23,'id',1,'<restapi type="select">
    <table name="api_process_log" alias="l"/>
    <filter type="and">
        <condition field="plugin_module_name" alias="e" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <joins>
        <join type="inner" table="api_event_handler" alias="e" condition="l.event_handler_id=e.id"/>
        <join type="inner" table="api_process_log_status" alias="s" condition="l.status_id=s.id"/>
    </joins>
    <select>
        <field name="id" table_alias="l" alias="id"/>
        <field name="created_on" table_alias="l" alias="Created"/>
        <field name="name" table_alias="s" alias="Status"/>
        <field name="status_info" table_alias="l" alias="Info"/>
        <field name="error_text" table_alias="l" alias="Error"/>
        <field name="plugin_module_name" table_alias="e" alias="Module"/>
    </select>
    <orderby>
        <field name="created_on" alias="l" sort="DESC"/>
    </orderby>
</restapi>');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
101,'LISTVIEW','default',31,'id',1,'<restapi type="select">
    <table name="api_user_apikey" alias="u"/>
    <filter type="or">
        <condition field="name" alias="u" value="$$query$$" operator="$$operator$$"/>
        <condition field="id" alias="u" value="$$query$$" operator="$$operator$$"/>
    </filter>
</restapi>', '{"__user_id@name": {},"name": {},"id": {}}');



INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
110,'LISTVIEW','default',12,'id',1,'<restapi type="select">
    <table name="api_table_view" alias="v"/>
    <orderby>
        <field name="table_id" alias="v" sort="DESC"/>
    </orderby>
</restapi>',
'{"__table_id@name": {},"name": {},"__type_id@name": {},"__solution_id@name": {}}');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
111,'LISTVIEW','default',32,'id',1,'<restapi type="select">
    <table name="api_mqtt_message_bus" alias="b"/>
    <orderby>
        <field name="topic" alias="b" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"topic": {},"regex": {},"alias": {},"broker_id": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
112,'LISTVIEW','default',33,'id',1,'<restapi type="select">
    <table name="api_email_mailbox" alias="b"/>
    <orderby>
        <field name="id" alias="b" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {},"imap_server": {},"imap_folder": {},"__type_id@name": {},"is_enabled": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
113,'LISTVIEW','default',35,'id',1,'<restapi type="select">
    <table name="api_email" alias="e"/>
    <orderby>
        <field name="id" alias="e" sort="DESC"/>
    </orderby>
</restapi>',
'{"id": {},"__mailbox_id@name": {},"message_from": {},"subject": {},"created_on": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
114,'LISTVIEW','default',39,'id',1,'<restapi type="select">
    <table name="api_group_rec_permission_type" alias="p"/>
    <orderby>
        <field name="id" alias="p" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
115,'LISTVIEW','default',40,'id',1,'<restapi type="select">
    <table name="api_group_rec_permission" alias="p"/>
    <orderby>
        <field name="table_id" alias="p" sort="ASC"/>
        <field name="group_id" alias="p" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"__type_id@name": {}, "__group_id@name": {},"__table_id@name": {}, "mode_read": {}, "mode_update": {}, "mode_delete": {}, "record_id_int": {}}');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
116,'LISTVIEW','default',44,'id',1,'<restapi type="select">
    <table name="api_activity" alias="a"/>
    <filter type="or">
        <condition field="subject" alias="a" value="$$query$$" operator="$$operator$$"/>
        <condition field="msg_text" alias="a" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="a" sort="DESC"/>
    </orderby>
</restapi>',
'{"id": {},"subject": {},"due_date": {}, "__type_id@name": {},"__staus_id@name": {},"__board_id@name": {}, "__lane_id@name": {} }');


INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
117,'LISTVIEW','default',46,'id',1,'<restapi type="select">
    <table name="api_record_reference" alias="r"/>
    <filter type="or">
        <condition field="name" alias="r" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="r" sort="DESC"/>
    </orderby>
</restapi>',
'{"id": {}, "__table_id@name": {},"record_id": {}, "__ref_table_id@name": {}, "ref_record_id": {} }');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
118,'LISTVIEW','default',47,'id',1,'<restapi type="select">
    <table name="api_activity_effort_unit" alias="a"/>
    <orderby>
        <field name="name" alias="a" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {}, "name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
119,'LISTVIEW','default',43,'id',1,'<restapi type="select">
    <table name="api_activity_board" alias="a"/>
    <orderby>
        <field name="name" alias="a" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {}, "name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
120,'LISTVIEW','default',45,'id',1,'<restapi type="select">
    <table name="api_activity_lane" alias="a"/>
    <orderby>
        <field name="name" alias="a" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {}, "name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
121,'LISTVIEW','default',48,'id',1,'<restapi type="select">
    <table name="api_currency" alias="a"/>
    <orderby>
        <field name="name" alias="a" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {}, "name": {},"exchange_rate":{}, "iso_code":{},"symbol":{} }');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
122,'LISTVIEW','default',51,'id',1,'<restapi type="select">
    <table name="api_http_header" alias="a"/>
    <orderby>
        <field name="name" alias="a" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {}, "name": {},"value":{}, "enabled":{},"scope":{} }');

-- after DELETE FROM api_table_view WHERE solution_id=1, otherwise they are deleted again on every run
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
123,'LISTVIEW','default',58,'id',1,'<restapi type="select">
    <table name="api_mqtt_broker" alias="b"/>
    <orderby>
        <field name="id" alias="b" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {},"host": {},"port": {},"use_tls": {},"qos": {},"is_enabled": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
124,'LISTVIEW','default',59,'id',1,'<restapi type="select">
    <table name="remote_action_permission" alias="r"/>
    <orderby>
        <field name="id" alias="r" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
125,'LISTVIEW','default',60,'id',1,'<restapi type="select">
    <table name="api_schedule" alias="s"/>
    <orderby>
        <field name="name" alias="s" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {},"cron": {},"action": {},"run_once": {},"last_run_on": {},"next_run_on": {},"is_enabled": {}}');
-- existing instances: add run_once to the unchanged list view
UPDATE api_table_view SET columns='{"id": {},"name": {},"cron": {},"action": {},"run_once": {},"last_run_on": {},"next_run_on": {},"is_enabled": {}}'
    WHERE id=125 AND columns='{"id": {},"name": {},"cron": {},"action": {},"last_run_on": {},"next_run_on": {},"is_enabled": {}}';

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
126,'LISTVIEW','default',61,'id',1,'<restapi type="select">
    <table name="api_ai_agent" alias="a"/>
    <orderby>
        <field name="name" alias="a" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {},"description": {},"max_steps": {},"allow_write": {},"owner_id": {},"is_enabled": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
127,'LISTVIEW','default',62,'id',1,'<restapi type="select">
    <table name="api_ai_agent_tool" alias="t"/>
    <orderby>
        <field name="agent_id" alias="t" sort="ASC"/>
        <field name="tool_id" alias="t" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"agent_id": {},"tool_id": {}}');

-- Notifications (docs/notification.md)
INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
128,'LISTVIEW','default',64,'id',1,'<restapi type="select">
    <table name="api_notification_status" alias="s"/>
    <filter type="or">
        <condition field="name" alias="s" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="s" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
129,'LISTVIEW','default',65,'id',1,'<restapi type="select">
    <table name="api_notification_channel" alias="c"/>
    <filter type="or">
        <condition field="name" alias="c" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="name" alias="c" sort="ASC"/>
    </orderby>
</restapi>',
'{"id": {},"name": {},"description": {}}');

INSERT IGNORE INTO api_table_view (id,type_id,name,table_id,id_field_name,solution_id,fetch_xml, columns) VALUES (
130,'LISTVIEW','default',66,'id',1,'<restapi type="select">
    <table name="api_notification" alias="n"/>
    <filter type="or">
        <condition field="message" alias="n" value="$$query$$" operator="$$operator$$"/>
        <condition field="status_id" alias="n" value="$$query$$" operator="$$operator$$"/>
    </filter>
    <orderby>
        <field name="id" alias="n" sort="DESC"/>
    </orderby>
</restapi>',
'{"id": {},"created_on": {},"channel_id": {},"status_id": {},"attempts": {},"sent_on": {},"message": {},"last_error": {}}');


/* out_data_formatter */
DELETE FROM api_data_formatter WHERE provider_id='MANUFACTURER';

INSERT IGNORE INTO api_data_formatter(id,name, table_id,type_id) VALUES (1,'$api_sub-table',7,2);

UPDATE api_data_formatter SET
name='$api_sub-table',
mime_type='text/html',
template_header='<div class="table-responsive">
<table class="table table-hover table-sm">
<thead>
<th>ID</th>
<th>User</th>
<th>Letzter Zugriff</th>
<th>Erstellt am</th>
</thead>
<tbody>
',
template_line='<tr onclick="url=\'/api/v1.0/data/{{ table_meta[\'alias\'] }}/{{ data[table_meta[\'id_field_name\']] }}{{ build_query_string(context) }}\';alert(url); ">
<td>{{ data[\'id\'] }}</td>
<td>{{ data[\'user_id\'] }}</td>
<td>{{ data[\'last_access_on\'] }}</td>
<td>{{ data[\'created_on\'] }}</td>
</tr>',
template_footer='</tbody>
</table>
</div>'
WHERE id=1 AND provider_id='MANUFACTURER';


INSERT IGNORE INTO api_data_formatter(id,name, table_id,type_id) VALUES (2,'$orm_datamodel',10,2);

UPDATE api_data_formatter SET
name='$orm_datamodel',
mime_type='text/text',
template_header='from services.orm import *
"""
table_name...:Table alias from api_table
table_alias..:Use this alias in the sql statements
"""',
template_line='
"""
Model for table {{ data[\'alias\'] }}
"""
{% set fields=metadata_table_fields(context, data[\'alias\'] ) -%}
class {{ data[\'alias\'] }}(BaseModel):
    {% for f in fields %}{% set pk=False -%}{% set is_read_only=False -%}
    {% if f[\'is_primary_key\'] == -1 -%}
    {% set pk=True %}{% endif -%}
    {% if f[\'is_read_only\'] == -1 -%}
    {% set is_read_only=True %}{% endif -%}
    {{ f[\'name\'] }}={{ f[\'orm_classname\']}}(pk={{ pk }}, is_read_only={{ is_read_only }})
    {% if not f[\'referenced_table_name\'] == None -%}
    {{ f[\'name\'] }}_name={{ f[\'orm_classname\']}}(is_ref_info=True, is_read_only=True)
    {{ f[\'name\'] }}_url={{ f[\'orm_classname\']}}(is_ref_info=True, is_read_only=True)
    {% endif -%}
    {% endfor -%}
    class Meta:
        table_name="{{ data[\'alias\'] }}"
        table_alias="{{ data[\'alias\'] }}"',
template_footer=''
WHERE id=2 AND provider_id='MANUFACTURER';



INSERT IGNORE INTO api_data_formatter(id,name, table_id,type_id) VALUES (3,'$html_table',Null,2);

UPDATE api_data_formatter SET
name='$html_table',
mime_type='text/html',
template_header='{% set cols=context.get_arg("view_columns","").split(\',\') -%}
<div class="table-responsive">
<table class="table table-hover table-sm">
<thead>
{% for col in cols %}
    {% for fld in columns -%}
        {% if fld[\'name\']==col -%}
            <th>{{ fld[\'label\'] }}</th>
        {% endif -%}
    {% endfor -%}
{% endfor -%}
</thead>
<tbody>',
template_line='
{% set cols=context.get_arg("view_columns","").split(\',\') -%}
<tr>
{% for col in cols %}

    {% if col=="id" -%}
        <td><a href="/api/v1.0/data/{{ table_alias }}/{{ data[col] }}?__pagemode=dataformupdateclose&app_id={{ context.get_arg("app_id","1") }}&view=$default_ui" target="_blank">{{ data[col] }}</a>
    {% else -%}
        <td>{{ data[col] }}</td>
    {% endif -%}
    
{% endfor -%}
<tr>
',
template_footer='
</tbody>
</table>
</div>
<div>
{% set dbg_level=get_debug_level(context) -%}
{% if dbg_level==0 -%}
    <div style="margin-top:2px;padding-left:10px;background-color: #FFCCCB;font-weight:bold;border-radius: 18px">
    {{ context.get_args() }}
    </div>
{% endif -%}

{% set div_name=context.get_arg("view_tag1","") -%}
{% set referenced_field_name=context.get_arg("filter_field_name","") -%}
{% set filter_value=context.get_arg("filter_value","") -%}
{% set cols=context.get_arg("view_columns","") -%}
{% set page=context.get_arg("page","0") | int -%}
{% set page_size=context.get_arg("page_size","5") -%}
{% set next_page=page+1 -%}
{% set previous_page=page-1 -%}
{% if previous_page<0 -%}
    {% set previous_page=0 -%}
{% endif -%}

<div class="btn-group btn-group-sm" role="group" aria-label="...">
<button type="button" class="btn btn-outline-primary" onclick=\'window.location="/api/v1.0/data/{{ table }}?view=$default_ui&main_table_id="+tableId+"&main_record_id="+recordId;\'>Neu</button>

<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","{{ page }}", "{{ page_size }}", "easy")
;\'>Aktualisieren</button>

<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","0", "{{ page_size }}", "easy")
;\'><</button>
<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","{{ previous_page }}", "{{ page_size }}", "easy")
;\'><<</button>
<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","{{ next_page }}", "{{ page_size }}", "easy")
;\'>>></button>
<button type="button" class="btn btn-outline-primary" onclick=\'alert("Last");\'>></button>
</div>


Page:{{ next_page }}
'
WHERE id=3 AND provider_id='MANUFACTURER';

/* sublist with file link */
INSERT IGNORE INTO api_data_formatter(id,name, table_id,type_id) VALUES (4,'$html_table_file',Null,2);

UPDATE api_data_formatter SET
name='$html_table_file',
mime_type='text/html',
template_header='{% set cols=context.get_arg("view_columns","").split(\',\') -%}
<div class="table-responsive">
<table class="table table-hover table-sm">
<thead>
<th>ID</th>
<th>File</th>
</thead>
<tbody>',
template_line='
{% set cols=context.get_arg("view_columns","").split(\',\') -%}
<tr>

<td><a href="/api/v1.0/data/{{ table_alias }}/{{ data[\'id\'] }}?__pagemode=dataformupdateclose&app_id={{ context.get_arg("app_id","1") }}&view=$default_ui" target="_blank">{{ data[\'id\'] }}</a>
<td><a href="/api/v1.0/file/{{ data[\'path\'] }}" target="_blank">{{ data[\'name\'] }}</a></td>

<tr>
',
template_footer='
</tbody>
</table>
</div>
<div>
{% set dbg_level=get_debug_level(context) -%}
{% if dbg_level==0 -%}
    <div style="margin-top:2px;padding-left:10px;background-color: #FFCCCB;font-weight:bold;border-radius: 18px">
    {{ context.get_args() }}
    </div>
{% endif -%}

{% set div_name=context.get_arg("view_tag1","") -%}
{% set referenced_field_name=context.get_arg("filter_field_name","") -%}
{% set filter_value=context.get_arg("filter_value","") -%}
{% set cols=context.get_arg("view_columns","") -%}
{% set page=context.get_arg("page","0") | int -%}
{% set page_size=context.get_arg("page_size","5") -%}
{% set next_page=page+1 -%}
{% set previous_page=page-1 -%}
{% if previous_page<0 -%}
    {% set previous_page=0 -%}
{% endif -%}

<div class="btn-group btn-group-sm" role="group" aria-label="...">
<button type="button" class="btn btn-outline-primary" onclick=\'window.location="/ui/v1.0/data/{{ table_alias }}";\'>Neu</button>

<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","{{ page }}", "{{ page_size }}", "$html_table_file", "complex")
;\'>Aktualisieren</button>

<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","0", "{{ page_size }}", "$html_table_file", "complex")
;\'><</button>
<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","{{ previous_page }}", "{{ page_size }}", "$html_table_file", "complex")
;\'><<</button>
<button type="button" class="btn btn-outline-primary" onclick=\'getSubList("{{ div_name }}", "{{ table_alias }}","{{referenced_field_name}}","{{ filter_value }}","{{ cols }}","{{ next_page }}", "{{ page_size }}", "$html_table_file", "complex")
;\'>>></button>
<button type="button" class="btn btn-outline-primary" onclick=\'alert("Last");\'>></button>
</div>


Page:{{ next_page }}
'
WHERE id=4 AND provider_id='MANUFACTURER';





/* default jinja template ui via rest api */
INSERT IGNORE INTO api_data_formatter(id,name, table_id,type_id) VALUES (5,'$default_ui',Null,1);
UPDATE api_data_formatter SET
mime_type='text/html',
template_header=null,
template_line=null,
template_footer=null,
template_file='templates/base/dataform.htm',
page_mode='dataformupdate'
WHERE id=5 AND provider_id='MANUFACTURER';

INSERT IGNORE INTO api_data_formatter(id,name, table_id,type_id) VALUES (6,'$default_ui',Null,2);
UPDATE api_data_formatter SET
mime_type='text/html',
template_header=null,
template_line=null,
template_footer=null,
template_file='templates/base/dataform.htm',
page_mode='dataforminsert'
WHERE id=6 AND provider_id='MANUFACTURER';

INSERT IGNORE INTO api_data_formatter(id,name, table_id,type_id) VALUES (7,'$default_ui_list',Null,2);
UPDATE api_data_formatter SET
mime_type='text/html',
template_header=null,
template_line=null,
template_footer=null,
template_file='templates/base/datalist.htm',
page_mode='dataformlist'
WHERE id=7 AND provider_id='MANUFACTURER';



/* api_file (system files) */
INSERT IGNORE INTO api_file (name,path,text,mode,mime_type) VALUES 
    ('restapi_form.js','wwwroot/js/restapi_form.js','','text','text/js');

INSERT IGNORE INTO api_group_rec_permission(type_id, group_id, table_id, record_id_int, mode_read) VALUES(
   1, 100,20, (SELECT id FROM api_file WHERE path='wwwroot/js/restapi_form.js'), -1);

UPDATE api_file SET text='
    // do not change this code!
    // see basedata.sql
    function _(el) {
        return document.getElementById(el);
    }

    function deleteRecord(table, id) {
        if (confirm("Delete record?") == true) {
            text = "You pressed OK!";
            urlDelete=\'/api/v1.0/data/\'+table+\'/\'+id;
            urlRedirect=\'/api/v1.0/data/view/\'+table+\'/default?\'+queryString

            axios.delete(urlDelete)
              .then(function (response) {
                window.location=urlRedirect
                console.log(response);
              })
              .catch(function (error) {
                alert(\'cannot delete the record\');
                console.log(error);
              })
              .then(function () {
                // always executed
              });
        }
    }

    // all fields of the form frmData as one object (values as text), used by saveRecord
    // and by the table actions (client_data, docs/table-actions.md)
    function formToJson() {
        var object = {};
        var frm=document.getElementById("frmData");
        if (!frm) return object;
        new FormData(frm).forEach(function(value, key){
            object[key] = value;
        });
        return object;
    }

    function saveRecord(table, id){

        if (pagemode=="dataformupdate" | pagemode=="dataformupdateclose") {
            url=\'/api/v1.0/data/\'+table+\'/\'+id;
            method=\'put\';
        } else if (pagemode=="dataforminsert") {
            url=\'/api/v1.0/data/\'+table;
            method=\'post\';
        }

        var json = JSON.stringify(formToJson());
        
        axios({
            method: method,
            url: url,
            data: json,
            headers: { "Content-Type": "application/json" },
            }).then(function (response) {
                console.log(response);
                setDataStatus(false, \'\');
                if (pagemode==\'dataformupdateclose\') {
                  window.close();
                }

                if (pagemode==\'dataforminsert\') {
                    data=response[\'data\'];
                    window.location=\'/api/v1.0/data/\'+table+\'/\'+data[\'inserted_id\']+\'?view=$default_ui\';
                }
              })
              .catch(function (error) {
                var msg=(error.response && error.response.data && error.response.data.message) ? error.response.data.message : error;
                alert(\'cannot save the record: \'+msg);
                setDataStatus(true, error);
                console.log(error);
              })
              .then(function () {
                // always executed
              });

    }

    function getSubList(div_name, referenced_table_alias,referenced_field_name,value,columns,page, page_size, view="$html_table", mode="easy") {
        //mode=easy or complex
        var endpoint="";

        if (mode==\'easy\') {
            endpoint=\'/api/v1.0/data/\'+referenced_table_alias;
        } else {
            endpoint=\'/api/v1.0/data/relation/\'+referenced_table_alias+\'/\'+table+\'/\'+value;
        }

        var url=endpoint+
            \'?view=\'+view+
            \'&filter_field_name=\'+referenced_field_name+
            \'&filter_value=\'+value+
            \'&view_columns=\'+columns+
            \'&page=\'+page+
            \'&page_size=\'+page_size+
            \'&view_tag1=\'+div_name+
            \'&api_cmd=save\'+
            \'&app_id=\'+appId+
            \'&api_token=\'+div_name+\'_\'+referenced_table_alias+\'_\'+referenced_field_name
              
        console.log(url);
        axios.get(url)
        .then(function (response) {
            console.log(response.data);
            document.getElementById("div_sub_table_"+div_name).innerHTML=response.data;
        })
        .catch(function (error) {
            document.getElementById("div_sub_table_"+div_name).innerHTML=error;
            console.log(error);
        })
        .then(function () {
            // always executed
        });
    }

    function setDataStatus(dirty, msg) {
        onChangeDataStatus(dirty, msg);   
    }

    function uploadFile(formElement=\'\', path=\'\', from_table_alias=\'\', from_record_id=\'\') {
        if(formElement==\'\')
            formElement=\'formfileupload\';
        
        var args=\'\';    

        if (from_table_alias!=\'\') {
            args=\'from_table_alias=\'+from_table_alias+\'&from_record_id=\'+from_record_id;
        }
        
        var formdata = new FormData(_(formElement));
        var ajax = new XMLHttpRequest();
        
        if(typeof onFileUpliadProgress === "function")
            ajax.upload.addEventListener("progress", onFileUpliadProgress, false);
        
        if(typeof onFileUploadComplete === "function")
            ajax.addEventListener("load", onFileUploadComplete, false);

        if(typeof onFileUploadError === "function")
            ajax.addEventListener("error", onFileUploadError, false);

        if(typeof onFileUploadAbort === "function")
            ajax.addEventListener("abort", onFileUploadAbort, false);

        ajax.open("POST", "/api/v1.0/file/"+path+\'?\'+args); 
        ajax.send(formdata);
    }
' WHERE path='wwwroot/js/restapi_form.js';


/* searchable dropdown (control 21, SELECTSEARCH) */
INSERT IGNORE INTO api_file (name,path,text,mode,mime_type) VALUES 
    ('restapi_combobox.js','wwwroot/js/restapi_combobox.js','','text','text/js');

INSERT IGNORE INTO api_group_rec_permission(type_id, group_id, table_id, record_id_int, mode_read) VALUES(
   1, 100,20, (SELECT id FROM api_file WHERE path='wwwroot/js/restapi_combobox.js'), -1);

UPDATE api_file SET text='
    // do not change this code!
    // see basedata.sql
    //
    // Searchable dropdown (control SELECTSEARCH) for every
    // <select data-restapi-combobox="1">. The select stays in the form and
    // holds the value, this script only puts a search on top of it.
    // Without this script the normal dropdown is shown.
    //
    // ASCII only, no backslash and no single quote: this code is a string in basedata.sql
    var restapiCombobox=(function() {
        var css=[
            ".restapi-combo {position: relative;}",
            ".restapi-combo-button {display: block; text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-height: calc(1.5em + .5rem + 2px);}",
            ".restapi-combo-button.restapi-combo-clearable {padding-right: 4rem;}",
            ".restapi-combo-clear {position: absolute; right: 2rem; top: 0; bottom: 0; padding: 0 .5rem; border: 0; background: transparent; color: #6c757d; font-size: 1.1rem; line-height: 1;}",
            ".restapi-combo-clear:hover {color: #212529;}",
            ".restapi-combo-panel {position: absolute; left: 0; right: 0; z-index: 1000; padding: .25rem; background: #fff; border: 1px solid #ced4da; border-radius: .25rem; box-shadow: 0 .5rem 1rem rgba(0,0,0,.15);}",
            ".restapi-combo-list {overflow-y: auto; margin-top: .25rem; font-size: .875rem;}",
            ".restapi-combo-group {padding: .35rem .5rem .1rem; font-weight: bold; color: #6c757d;}",
            ".restapi-combo-option {padding: .25rem .5rem; border-radius: .2rem; cursor: pointer; overflow-wrap: anywhere;}",
            ".restapi-combo-group ~ .restapi-combo-option.restapi-combo-grouped {padding-left: 1.25rem;}",
            ".restapi-combo-option[aria-selected=true] {font-weight: bold;}",
            ".restapi-combo-option.restapi-combo-active {background: #0d6efd; color: #fff;}",
            ".restapi-combo-empty {padding: .25rem .5rem; color: #6c757d;}"
        ].join(" ");

        function element(tag, className, parent) {
            var el=document.createElement(tag);
            el.className=className;
            if (parent) parent.appendChild(el);
            return el;
        }

        function groupOf(option) {
            return option.parentNode.tagName=="OPTGROUP" ? option.parentNode.label : "";
        }

        // every word must be in group, text or id, in any order.
        // Numeric ids only match as a whole, otherwise "kanal 1" finds id 12, 31, ...
        function matches(option, query) {
            if (query=="") return true;
            var id=option.value.toLowerCase();
            if (id==query) return true;
            var text=(groupOf(option)+" "+option.text+(/^[0-9]+$/.test(id) ? "" : " "+id)).toLowerCase();
            return query.split(" ").every(function(word) { return text.indexOf(word)>=0; });
        }

        function enhance(select) {
            if (select.restapiCombo) return;

            var options=[];     // visible options: {option, el}
            var active=-1;
            var listId=select.id+"_combo_list";

            var root=element("div", "restapi-combo");
            select.parentNode.insertBefore(root, select);
            root.appendChild(select);
            select.style.display="none";

            var button=element("button", "form-select form-select-sm restapi-combo-button", root);
            button.type="button";
            button.id=select.id+"_combo";
            button.setAttribute("aria-haspopup", "listbox");
            button.setAttribute("aria-expanded", "false");

            var clear=element("button", "restapi-combo-clear", root);
            clear.type="button";
            clear.tabIndex=-1;
            clear.textContent=String.fromCharCode(215);
            clear.title="Auswahl leeren";
            clear.setAttribute("aria-label", "Auswahl leeren");

            var panel=element("div", "restapi-combo-panel", root);
            panel.hidden=true;

            // no name: the search text is not part of the form data
            var input=element("input", "form-control form-control-sm", panel);
            input.type="text";
            input.placeholder="Suchen ...";
            input.autocomplete="off";
            input.spellcheck=false;
            input.setAttribute("role", "combobox");
            input.setAttribute("aria-label", "Suchen");
            input.setAttribute("aria-autocomplete", "list");
            input.setAttribute("aria-expanded", "true");
            input.setAttribute("aria-controls", listId);

            var list=element("div", "restapi-combo-list", panel);
            list.id=listId;
            list.setAttribute("role", "listbox");

            // the label belongs to the visible button now
            Array.prototype.forEach.call(select.labels || [], function(label) {
                label.id=label.id || select.id+"_combo_label";
                button.setAttribute("aria-labelledby", label.id+" "+button.id);
                label.htmlFor=button.id;
                // like a normal select: a click on the label sets the focus, but does not open the list
                label.addEventListener("click", function(event) {
                    event.preventDefault();
                    button.focus();
                });
            });

            function hasEmptyOption() {
                return Array.prototype.some.call(select.options, function(o) { return o.value==""; });
            }

            function sync() {
                var option=select.options[select.selectedIndex];
                var text="";
                if (option && option.value!="") {
                    text=(groupOf(option)!="" ? groupOf(option)+" "+String.fromCharCode(183)+" " : "")+option.text;
                }
                button.textContent=text;
                button.title=text;
                button.disabled=select.disabled;
                clear.hidden=select.disabled || select.value=="" || !hasEmptyOption();
                button.classList.toggle("restapi-combo-clearable", !clear.hidden);
            }

            function setValue(option) {
                if (option.selected) return;
                option.selected=true;
                // runs the onchange of the select (setDataStatus) and sync()
                select.dispatchEvent(new Event("change", {bubbles: true}));
            }

            function clearValue() {
                if (clear.hidden) return;
                setValue(Array.prototype.find.call(select.options, function(o) { return o.value==""; }));
            }

            function setActive(index) {
                if (options[active]) options[active].el.classList.remove("restapi-combo-active");
                active=index;
                if (!options[active]) {
                    input.removeAttribute("aria-activedescendant");
                    return;
                }
                var el=options[active].el;
                el.classList.add("restapi-combo-active");
                input.setAttribute("aria-activedescendant", el.id);
                // scroll only the list, not the page
                if (active==0) {
                    list.scrollTop=0;
                } else if (el.offsetTop-list.offsetTop<list.scrollTop) {
                    list.scrollTop=el.offsetTop-list.offsetTop;
                } else if (el.offsetTop-list.offsetTop+el.offsetHeight>list.scrollTop+list.clientHeight) {
                    list.scrollTop=el.offsetTop-list.offsetTop+el.offsetHeight-list.clientHeight;
                }
            }

            function render() {
                var query=input.value.toLowerCase().split(" ").filter(Boolean).join(" ");
                var lastGroup=null;
                var selected=0;
                options=[];
                list.textContent="";

                Array.prototype.forEach.call(select.options, function(option) {
                    if (option.value=="" || !matches(option, query)) return;
                    var group=groupOf(option);
                    if (group!="" && option.parentNode!=lastGroup) {
                        element("div", "restapi-combo-group", list).textContent=group;
                    }
                    lastGroup=option.parentNode;

                    var el=element("div", "restapi-combo-option"+(group!="" ? " restapi-combo-grouped" : ""), list);
                    el.id=listId+"_"+options.length;
                    el.textContent=option.text;
                    el.title="ID: "+option.value;
                    el.setAttribute("role", "option");
                    el.setAttribute("aria-selected", option.selected ? "true" : "false");
                    if (option.selected) selected=options.length;
                    options.push({option: option, el: el});
                });

                if (options.length==0) {
                    element("div", "restapi-combo-empty", list).textContent="Keine Treffer";
                }
                active=-1;
                setActive(query=="" ? selected : 0);
            }

            // opens upwards if there is more space between the fixed navbar and the button
            function place() {
                var nav=document.querySelector(".fixed-top");
                var footer=document.querySelector(".fixed-bottom");
                var rect=button.getBoundingClientRect();
                var above=rect.top-(nav ? nav.getBoundingClientRect().bottom : 0);
                var below=(footer ? footer.getBoundingClientRect().top : window.innerHeight)-rect.bottom;
                var up=below<300 && above>below;
                panel.style.top=up ? "auto" : "calc(100% + 2px)";
                panel.style.bottom=up ? "calc(100% + 2px)" : "auto";
                list.style.maxHeight=Math.max(100, Math.min(320, (up ? above : below)-60))+"px";
            }

            function open(text) {
                if (select.disabled || !panel.hidden) return;
                input.value=text;
                panel.hidden=false;
                button.setAttribute("aria-expanded", "true");
                place();
                render();
                input.focus({preventScroll: true});
            }

            function close(focusButton) {
                if (panel.hidden) return;
                if (focusButton) button.focus({preventScroll: true});
                panel.hidden=true;
                button.setAttribute("aria-expanded", "false");
            }

            function choose(index) {
                if (!options[index]) return;
                var option=options[index].option;
                close(true);
                setValue(option);
            }

            button.addEventListener("click", function() {
                if (panel.hidden) open(""); else close(true);
            });

            button.addEventListener("keydown", function(event) {
                if (event.ctrlKey || event.metaKey || event.altKey) return;
                if (event.key=="ArrowDown" || event.key=="ArrowUp") {
                    event.preventDefault();
                    open("");
                } else if (event.key=="Delete" || event.key=="Backspace") {
                    event.preventDefault();
                    clearValue();
                } else if (event.key.length==1 && event.key!=" ") {
                    event.preventDefault();
                    open(event.key);
                }
            });

            clear.addEventListener("click", function() {
                close(false);
                clearValue();
                button.focus({preventScroll: true});
            });

            input.addEventListener("input", render);

            // typing in the search is no change of the record
            input.addEventListener("change", function(event) { event.stopPropagation(); });

            input.addEventListener("keydown", function(event) {
                if (event.isComposing) return;
                if (event.key=="ArrowDown") {
                    event.preventDefault();
                    setActive(Math.min(active+1, options.length-1));
                } else if (event.key=="ArrowUp") {
                    event.preventDefault();
                    setActive(Math.max(active-1, 0));
                } else if (event.key=="Enter") {
                    // never submits the form
                    event.preventDefault();
                    choose(active);
                } else if (event.key=="Escape") {
                    event.preventDefault();
                    close(true);
                } else if (event.key=="Tab") {
                    // focus back to the button, the browser goes on from there
                    close(true);
                }
            });

            // keeps the focus in the search while clicking or scrolling in the list
            list.addEventListener("mousedown", function(event) { event.preventDefault(); });

            list.addEventListener("click", function(event) {
                choose(options.findIndex(function(o) { return o.el==event.target; }));
            });

            root.addEventListener("focusout", function(event) {
                if (!root.contains(event.relatedTarget)) close(false);
            });

            document.addEventListener("mousedown", function(event) {
                if (!root.contains(event.target)) close(false);
            });

            select.addEventListener("change", sync);
            select.restapiCombo={sync: sync};
            sync();
        }

        function init(parent) {
            Array.prototype.forEach.call((parent || document).querySelectorAll("select[data-restapi-combobox]"), enhance);
        }

        document.addEventListener("DOMContentLoaded", function() {
            var style=document.createElement("style");
            style.textContent=css;
            document.head.appendChild(style);
            init();
        });

        // the browser may restore form values after DOMContentLoaded (back button)
        window.addEventListener("pageshow", function() {
            Array.prototype.forEach.call(document.querySelectorAll("select[data-restapi-combobox]"), function(select) {
                if (select.restapiCombo) select.restapiCombo.sync();
            });
        });

        return {init: init};
    })();
' WHERE path='wwwroot/js/restapi_combobox.js';


/* menu "Aktionen" in the record form (docs/table-actions.md) */
INSERT IGNORE INTO api_file (name,path,text,mode,mime_type) VALUES 
    ('restapi_table_actions.js','wwwroot/js/restapi_table_actions.js','','text','text/js');

INSERT IGNORE INTO api_group_rec_permission(type_id, group_id, table_id, record_id_int, mode_read) VALUES(
   1, 100,20, (SELECT id FROM api_file WHERE path='wwwroot/js/restapi_table_actions.js'), -1);

UPDATE api_file SET text='
    // do not change this code!
    // see basedata.sql
    //
    // Menu "Aktionen" in the record form (docs/table-actions.md): lists the table
    // actions of the record with api_table_action_list and runs one with
    // api_table_action_execute. Uses the globals table, recordId and pagemode
    // (base.htm) and the elements table_action_menu, table_action_toggle and
    // table_action_items. Without actions the menu stays hidden.
    var restapiTableActions=(function() {
        function post(action, input) {
            return axios({
                method: "post",
                url: "/api/v1.0/action/"+action,
                data: JSON.stringify(input),
                headers: {"Content-Type": "application/json"}
            });
        }

        function errorText(error) {
            if (error.response && error.response.data && error.response.data.message)
                return error.response.data.message;
            return String(error);
        }

        function resultText(output) {
            if (output && output["$async"])
                return "Im Hintergrund gestartet, Job-ID: "+output["$async"]["process_id"];
            if (output && typeof output.message==="string")
                return output.message;
            return JSON.stringify(output, null, 2);
        }

        function showResult(title, text, ok) {
            var box=document.getElementById("table_action_result");
            if (!box) {
                box=document.createElement("div");
                box.id="table_action_result";
                var content=document.getElementById("content");
                content.insertBefore(box, content.firstChild);
            }
            box.className="alert alert-dismissible m-2 "+(ok ? "alert-success" : "alert-danger");
            box.innerHTML="";

            var head=document.createElement("strong");
            head.textContent=title;
            box.appendChild(head);

            var body=document.createElement("pre");
            body.className="mb-0 mt-1";
            body.style.whiteSpace="pre-wrap";
            body.textContent=text;
            box.appendChild(body);

            var close=document.createElement("button");
            close.type="button";
            close.className="btn-close";
            close.setAttribute("aria-label", "Schließen");
            close.onclick=function() { box.remove(); };
            box.appendChild(close);
        }

        function unsaved() {
            var el=document.getElementById("data_status_footer_not_saved");
            return el && el.style.display!=="none";
        }

        function run(item) {
            var input={table_alias: table, id: recordId, name: item.name};
            if (item.accept_client_data && typeof formToJson==="function") {
                // the action gets the fields of the form, saved or not
                input.client_data=formToJson();
            } else if (unsaved() && !confirm("Änderungen sind nicht gespeichert. Aktion trotzdem ausführen?")) {
                return;
            }
            post("api_table_action_execute", input)
                .then(function(response) { showResult(item.label, resultText(response.data), true); })
                .catch(function(error) { showResult(item.label, errorText(error), false); });
        }

        function closeMenu() {
            var list=document.getElementById("table_action_items");
            list.classList.remove("show");
            document.getElementById("table_action_toggle").setAttribute("aria-expanded", "false");
        }

        function render(actions) {
            var menu=document.getElementById("table_action_menu");
            var list=document.getElementById("table_action_items");
            list.innerHTML="";
            actions.forEach(function(item) {
                var li=document.createElement("li");
                var a=document.createElement("a");
                a.className="dropdown-item";
                a.href="#";
                a.textContent=item.label;
                if (item.description) a.title=item.description;
                a.onclick=function(event) {
                    event.preventDefault();
                    closeMenu();
                    run(item);
                };
                li.appendChild(a);
                list.appendChild(li);
            });
            menu.style.display=(actions.length>0) ? "" : "none";
        }

        function init() {
            var menu=document.getElementById("table_action_menu");
            if (!menu || recordId==="" || (pagemode!=="dataformupdate" && pagemode!=="dataformupdateclose"))
                return;

            var toggle=document.getElementById("table_action_toggle");
            var list=document.getElementById("table_action_items");
            toggle.onclick=function(event) {
                event.preventDefault();
                event.stopPropagation();
                var open=list.classList.toggle("show");
                toggle.setAttribute("aria-expanded", open ? "true" : "false");
            };
            document.addEventListener("click", function(event) {
                if (!menu.contains(event.target)) closeMenu();
            });

            post("api_table_action_list", {table_alias: table})
                .then(function(response) { render(response.data.actions || []); })
                .catch(function(error) { console.log(error); });
        }

        document.addEventListener("DOMContentLoaded", init);

        return {init: init, run: run};
    })();
' WHERE path='wwwroot/js/restapi_table_actions.js';


/* panel "Eigenschaften" with the additional data of a record in the record form (docs/record-meta.md) */
INSERT IGNORE INTO api_file (name,path,text,mode,mime_type) VALUES 
    ('restapi_record_meta.js','wwwroot/js/restapi_record_meta.js','','text','text/js');

INSERT IGNORE INTO api_group_rec_permission(type_id, group_id, table_id, record_id_int, mode_read) VALUES(
   1, 100,20, (SELECT id FROM api_file WHERE path='wwwroot/js/restapi_record_meta.js'), -1);

UPDATE api_file SET text='
    // do not change this code!
    // see basedata.sql
    //
    // Panel "Eigenschaften" right of the fields in the record form (docs/record-meta.md):
    // shows the additional data of the record (api_record_meta) read only, loaded with
    // the action api_record_meta_list. Uses the globals table, recordId and pagemode
    // (base.htm) and the elements record_meta_panel and record_meta_items
    // (dataform.htm). Without entries the panel stays hidden.
    var restapiRecordMeta=(function() {
        var LONG_TEXT=80;

        function value(item) {
            if (item.value_text!==null && item.value_text!==undefined && item.value_text!=="")
                return String(item.value_text);
            if (item.value_str!==null && item.value_str!==undefined && item.value_str!=="")
                return String(item.value_str);
            if (item.value_int!==null && item.value_int!==undefined)
                return String(item.value_int);
            return "";
        }

        // json is shown indented, other text as it is
        function pretty(text) {
            var start=text.trim().charAt(0);
            if (start!=="{" && start!=="[")
                return text;
            try {
                return JSON.stringify(JSON.parse(text), null, 2);
            } catch (e) {
                return text;
            }
        }

        function element(tag, className, text) {
            var el=document.createElement(tag);
            if (className) el.className=className;
            if (text!==undefined) el.textContent=text;
            return el;
        }

        function renderItem(item) {
            var block=element("div", "border-bottom py-2");

            var title=item.type || ("Typ "+item.type_id);
            if (item.user) title=title+" ("+item.user+")";
            var head=element("div", "small fw-bold", title);
            if (item.type_description) head.title=item.type_description;
            block.appendChild(head);

            var text=pretty(value(item));
            if (text.length>LONG_TEXT || text.indexOf(String.fromCharCode(10))>=0) {
                var details=element("details", "small");
                details.appendChild(element("summary", "text-truncate", text.substring(0, LONG_TEXT)));
                var pre=element("pre", "mb-0 small", text);
                pre.style.whiteSpace="pre-wrap";
                pre.style.wordBreak="break-word";
                details.appendChild(pre);
                block.appendChild(details);
            } else {
                block.appendChild(element("div", "small text-break", text));
            }

            if (item.created_on)
                block.appendChild(element("div", "text-muted", String(item.created_on).replace("T", " "))).style.fontSize="0.75em";
            return block;
        }

        function render(output) {
            var items=output.items || [];
            if (items.length===0) return;
            var list=document.getElementById("record_meta_items");
            list.innerHTML="";
            items.forEach(function(item) { list.appendChild(renderItem(item)); });
            if (output.truncated)
                list.appendChild(element("div", "small text-muted pt-2", "Weitere Einträge werden nicht angezeigt."));
            document.getElementById("record_meta_panel").style.display="";
        }

        function init() {
            var panel=document.getElementById("record_meta_panel");
            if (!panel || recordId==="" || (pagemode!=="dataformupdate" && pagemode!=="dataformupdateclose"))
                return;
            axios({
                method: "post",
                url: "/api/v1.0/action/api_record_meta_list",
                data: JSON.stringify({table_alias: table, id: recordId}),
                headers: {"Content-Type": "application/json"}
            }).then(function(response) {
                render(response.data);
            }).catch(function(error) {
                console.log(error);
            });
        }

        document.addEventListener("DOMContentLoaded", init);

        return {init: init};
    })();
' WHERE path='wwwroot/js/restapi_record_meta.js';




/* add the system fields (sys_row_id) to the tables of api_table, which is empty when install.sql runs on a new database */
call api_proc_prepare_api_tables();
