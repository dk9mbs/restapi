DROP PROCEDURE IF EXISTS api_proc_create_table_field_instance;
DROP PROCEDURE IF EXISTS api_proc_logger;
DROP PROCEDURE IF EXISTS api_proc_prepare_api_tables;
DROP PROCEDURE IF EXISTS api_proc_execute;

delimiter //

CREATE PROCEDURE api_proc_logger(IN title varchar(100), IN msg text)
BEGIN
    SELECT concat(title,'\n| =======================\n| ',msg) AS logger;
END//


CREATE PROCEDURE api_proc_create_table_field_instance(IN pitable_id int,
                                                    IN pipos int,
                                                    IN piname varchar(250),
                                                    IN pilabel varchar(50),
                                                    IN pitype_id varchar(50),
                                                    IN picontrol_id int,
                                                    IN picontrol_config text,
                                                    OUT poid int)
BEGIN
    set poid = -1;

    IF EXISTS (SELECT * FROM api_table_field WHERE table_id=pitable_id AND name=piname) THEN
        /* call api_proc_logger("Field instance exists", CONCAT( 'name:', CONVERT(piname, char), " table_id:", CONVERT(pitable_id, char)) ); */
        SELECT id INTO poid FROM api_table_field WHERE table_id=pitable_id AND name=piname LIMIT 1;

        UPDATE api_table_field set pos=pipos,name=piname,label=pilabel,control_id=picontrol_id,control_config=picontrol_config
            WHERE id=poid AND provider_id='MANUFACTURER';

    ELSE
        /* call api_proc_logger("Field instance not exists", CONCAT( 'name:', CONVERT(piname, char), " table_id:", CONVERT(pitable_id, char)) ); */
        INSERT INTO api_table_field (pos, table_id,name,field_name,label,type_id,control_id,control_config)
            VALUES
            (pipos, pitable_id, piname,piname, pilabel, pitype_id, picontrol_id, picontrol_config);
        SELECT LAST_INSERT_ID() INTO poid;
    END IF;
END//
delimiter ;


delimiter //
CREATE PROCEDURE api_proc_execute(IN sql_query text)
BEGIN
    call api_proc_logger('Fill Fields', sql_query);
    PREPARE stmt FROM sql_query;
    EXECUTE stmt;
    DEALLOCATE PREPARE stmt;
END//
delimiter ;


delimiter //
CREATE PROCEDURE api_proc_prepare_api_tables()
BEGIN
    /* 
    Fuegt die notwendigen Systemfelder an alle api Tabellen hinzu
    */
    declare done boolean default false;
    declare loc_id int;
    declare loc_table_name varchar(250);
    declare sql_update text;
    declare id_field_name varchar(50);

    declare table_cursor cursor for
       select id,table_name from api_table order by id;

    declare continue handler for not found set done = true;

    open table_cursor;
    loop1: loop
        fetch table_cursor into loc_id, loc_table_name;
        if done=true then
            leave loop1;
        end if;

        SET id_field_name = 'sys_row_id';

        /* Do never drop the system fields */
        /*
        SET sql_update = CONCAT('alter table ', loc_table_name ,' drop key if exists unique_key_dummy_', id_field_name);
        call api_proc_logger('Create Unique Index: data_hub_id', sql_update);
        call api_proc_execute(sql_update);

        SET sql_update = CONCAT('ALTER TABLE ', loc_table_name, ' DROP column IF EXISTS ', id_field_name);
        call api_proc_logger('Drop system field: data_hub_id', sql_update);
        call api_proc_execute(sql_update);
        */
        /* Do never drop the system fields */


        SET sql_update = CONCAT('ALTER TABLE ', loc_table_name, ' ADD COLUMN IF NOT EXISTS ', id_field_name , ' varchar(50) NOT NULL DEFAULT UUID()');
        /* call api_proc_logger('Add system field: data_hub_id', sql_update); */
        call api_proc_execute(sql_update);

        SET sql_update = CONCAT('UPDATE ',loc_table_name, ' SET ', id_field_name ,'=UUID() WHERE ', id_field_name, ' IS NULL OR ', id_field_name ,'=\'\'');
        /* call api_proc_logger('Fill Fields', sql_update); */
        call api_proc_execute(sql_update);

        SET sql_update = CONCAT('ALTER TABLE ', loc_table_name, ' ADD UNIQUE KEY IF NOT EXISTS unique_key_' , loc_table_name , '_', id_field_name, ' (', id_field_name, ')');
        /* call api_proc_logger('Create Unique Index: data_hub_id', sql_update); */
        call api_proc_execute(sql_update);

    end loop loop1;

    close table_cursor;
END//
delimiter ;




/*
Record based security core function
*/
DROP FUNCTION IF EXISTS api_fn_rec_permission;
DELIMITER //

CREATE FUNCTION api_fn_rec_permission (
    user_name varchar(50), 
    table_alias varchar(50), 
    record_id varchar(50),
    mode varchar(50)
)
RETURNS INT
BEGIN
    DECLARE permission int;
    DECLARE table_id int;
    DECLARE user_id int;

    SELECT id INTO user_id FROM api_user WHERE username=user_name;
    SELECT id INTO table_id FROM api_table WHERE alias=table_alias;

    select p.id INTO permission from api_group_rec_permission p 
        INNER JOIN api_user_group ug ON ug.group_id=p.group_id
        WHERE ug.user_id=user_id 
            AND p.table_id=table_id 
            AND p.record_id_int=record_id 
            AND p.mode_read=-1 LIMIT 1;

    RETURN permission;
END; //
DELIMITER ;

/*
select id,api_fn_rec_permission('root','api_file',id, 'READ') AS group_rec_permission_id from api_file 
    WHERE api_fn_rec_permission('root','api_file',id, 'READ')>0;
*/

CREATE TABLE IF NOT EXISTS dummy (
    id int NOT NULL auto_increment,
    name varchar(50) NOT NULL,
    Port int NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* test table whose alias (dummy_alias) differs from the table name */
CREATE TABLE IF NOT EXISTS dummy_table (
    id int NOT NULL auto_increment,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* api_provider */
CREATE TABLE IF NOT EXISTS api_provider(
    id varchar(50) NOT NULL,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;


CREATE TABLE IF NOT EXISTS api_solution(
    id int NOT NULL,
    name varchar(50)NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* installed state of a solution (module store, docs/module-store.md 4.2) */
ALTER TABLE api_solution ADD COLUMN IF NOT EXISTS installed_commit varchar(40) NULL COMMENT 'installed commit (full SHA), empty if unknown';
ALTER TABLE api_solution ADD COLUMN IF NOT EXISTS installed_on datetime NULL COMMENT 'time of the last installation';
ALTER TABLE api_solution ADD COLUMN IF NOT EXISTS installed_from varchar(250) NULL COMMENT 'github or the folder of solution.py -p';


/* controls */
CREATE TABLE IF NOT EXISTS api_table_field_control(
    id int NOT NULL,
    name varchar(50) NOT NULL,
    control varchar(250) NOT NULL DEFAULT 'INPUT',
    control_config text NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(name)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

DROP TRIGGER IF EXISTS api_table_field_control_before_insert;
delimiter //
create trigger api_table_field_control_before_insert before insert on api_table_field_control
for each row
begin
   if (NEW.control_config is null or NEW.control_config='' ) then
      set NEW.control_config = '{}';
   end if;
end
//
delimiter ;

CREATE TABLE IF NOT EXISTS api_table_field_type(
    id varchar(50) NOT NULL,
    name varchar(50) NOT NULL,
    control_id int NOT NULL DEFAULT '0' COMMENT 'Default control id for the ui',
    FOREIGN KEY (control_id) REFERENCES api_table_field_control(id),
    orm_classname varchar(100) NOT NULL DEFAULT 'DefaultField' COMMENT 'Name of the orm mapper class',
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_table_field_type ADD COLUMN IF NOT EXISTS control_id int NOT NULL DEFAULT '1' COMMENT '';
ALTER TABLE api_table_field_type ADD CONSTRAINT FOREIGN KEY IF NOT EXISTS (control_id) REFERENCES api_table_field_control (id);
ALTER TABLE api_table_field_type ADD COLUMN IF NOT EXISTS
    orm_classname varchar(100) NOT NULL DEFAULT 'DefaultField' COMMENT 'Name of the orm mapper class';


CREATE TABLE IF NOT EXISTS api_table (
    id int NOT NULL AUTO_INCREMENT,
    name varchar(250) NOT NULL DEFAULT '',
    alias varchar(250) NOT NULL,
    table_name varchar(250) NOT NULL,
    id_field_name varchar(250) NOT NULL,
    id_field_type varchar(50) NOT NULL COMMENT 'String,Int',
    desc_field_name varchar(250) NOT NULL COMMENT 'Name of the description field',
    enable_audit_log smallint NOT NULL DEFAULT '0',
    enable_record_permission smallint NOT NULL DEFAULT '0' COMMENT '0=disabled -1=enabled',
    enable_dms smallint NOT NULL DEFAULT '0' COMMENT 'Activate DMS for this table',
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    FOREIGN KEY(id_field_type) REFERENCES api_table_field_type(id),
    PRIMARY KEY(id),
    UNIQUE KEY(alias),
    UNIQUE KEY(table_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_table ADD COLUMN IF NOT EXISTS name varchar(250) NOT NULL DEFAULT '' AFTER id;
ALTER TABLE api_table ADD COLUMN IF NOT EXISTS enable_record_permission smallint NOT NULL DEFAULT '0' COMMENT '' AFTER enable_audit_log;
ALTER TABLE api_table ADD COLUMN IF NOT EXISTS enable_dms smallint NOT NULL DEFAULT '0' COMMENT 'Activate DMS for this table' AFTER enable_record_permission;
ALTER TABLE api_table ADD COLUMN IF NOT EXISTS description text NULL COMMENT 'Beschreibung der Tabelle (z. B. für MCP/KI)' AFTER name;

/* formatter */
CREATE TABLE IF NOT EXISTS api_data_formatter_type(
    id int NOT NULL COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_data_formatter(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(100) NOT NULL COMMENT '',
    table_id int NULL COMMENT '',
    template_header text NULL COMMENT 'Jinja header template',
    template_line text NULL COMMENT 'Jinja body template',
    template_footer text NULL COMMENT 'Jinja footer template',
    template_file varchar(250) NULL COMMENT 'Template File (Jinja)',
    line_separator varchar(5) NULL COMMENT 'Line seperatur',
    file_name varchar(250) NULL COMMENT 'Filename in case of download the file',
    content_disposition varchar(50) NULL COMMENT 'Using in http header',
    type_id int NOT NULL,
    mime_type varchar(100) NOT NULL DEFAULT 'application/text',
    page_mode varchar(50) NULL COMMENT 'Pagemode for Jinja file base templates',
    provider_id varchar(50) NOT NULL DEFAULT 'MANUFACTURER',
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    FOREIGN KEY(type_id) REFERENCES api_data_formatter_type(id),
    FOREIGN KEY(table_id) REFERENCES api_table(id),
    FOREIGN KEY(provider_id) REFERENCES api_provider(id),
    UNIQUE KEY(name, table_id, type_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_data_formatter ADD COLUMN IF NOT EXISTS  mime_type varchar(100) NOT NULL DEFAULT 'text/html' AFTER type_id;
ALTER TABLE api_data_formatter ADD COLUMN IF NOT EXISTS  provider_id varchar(50) NOT NULL DEFAULT 'MANUFACTURER' AFTER type_id;
ALTER TABLE api_data_formatter ADD COLUMN IF NOT EXISTS  line_separator varchar(5) NULL COMMENT 'Line seperatur' AFTER template_footer;
ALTER TABLE api_data_formatter ADD COLUMN IF NOT EXISTS  file_name varchar(250) NULL COMMENT 'Filename in case of download the file' AFTER line_separator;
ALTER TABLE api_data_formatter ADD COLUMN IF NOT EXISTS  content_disposition varchar(50) NULL COMMENT 'Using in http header' AFTER file_name;
ALTER TABLE api_data_formatter ADD COLUMN IF NOT EXISTS  template_file varchar(250) NULL COMMENT 'Template File (Jinja)' AFTER template_footer;
ALTER TABLE api_data_formatter ADD COLUMN IF NOT EXISTS page_mode varchar(50) NULL COMMENT 'Pagemode for Jinja file base templates' AFTER mime_type;

ALTER TABLE api_data_formatter ADD FOREIGN KEY IF NOT EXISTS (provider_id) REFERENCES api_provider(id);
ALTER TABLE api_data_formatter ADD UNIQUE KEY IF NOT EXISTS (name, table_id, type_id);

CREATE TABLE IF NOT EXISTS api_table_field_lookup_function(
    id int NOT NULL COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS api_table_field(
    id int NOT NULL AUTO_INCREMENT,
    pos int NOT NULL DEFAULT '10' COMMENT 'Position for ui forms',
    table_id int NOT NULL COMMENT 'ID from the sourcetable',
    label varchar(50) NOT NULL COMMENT 'Label/Columnheader for listviews and forms',
    name varchar(250) NOT NULL COMMENT 'Fieldname (source)',
    field_name varchar(250) NULL COMMENT 'Pyhs. fieldname',
    is_lookup smallint NOT NULL DEFAULT '0' COMMENT '0=No 1=YES',
    lookup_function_id int NULL COMMENT '',
    is_virtual smallint NOT NULL DEFAULT '0' COMMENT 'Virtual field not exists on the database',
    is_primary_key smallint NOT NULL DEFAULT '0' COMMENT 'Primary KEY Col',
    type_id varchar(50) NOT NULL COMMENT 'type of field',
    size int NOT NULL DEFAULT '0' COMMENT 'the size in case of string',
    allow_null smallint NOT NULL DEFAULT '0',
    is_read_only smallint NOT NULL DEFAULT '0' COMMENT '',
    default_value varchar(250) NULL,
    referenced_table_name varchar(250) NULL COMMENT 'referenced table name',
    referenced_table_id int NULL COMMENT 'api_table id',
    referenced_field_name varchar(250) NULL COMMENT 'Field from the referenced table',
    referenced_value_field_name varchar(250) NULL COMMENT 'Field foir the lookup function (sum ...)',
    control_id int NULL COMMENT 'control_id',
    formatter varchar(250) NULL COMMENT 'Formatter',
    control_config text NOT NULL COMMENT 'Overwrite the type config',
    provider_id varchar(50) NOT NULL DEFAULT 'MANUFACTURER',
    UNIQUE KEY(table_id, name),
    FOREIGN KEY(table_id) REFERENCES api_table(id),
    FOREIGN KEY(type_id) REFERENCES api_table_field_type(id),
    FOREIGN KEY(control_id) REFERENCES api_table_field_control(id),
    FOREIGN KEY(provider_id) REFERENCES api_provider(id),
    FOREIGN KEY(lookup_function_id) REFERENCES api_table_field_lookup_function(id),
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS referenced_table_id int NULL COMMENT 'api_table id' AFTER referenced_table_name;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS field_name varchar(250) NULL COMMENT 'Pyhs. fieldname' AFTER name;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS is_virtual smallint NOT NULL DEFAULT '0' COMMENT 'Virtual field not exists on the database' AFTER is_lookup;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS provider_id varchar(50) NOT NULL DEFAULT 'MANUFACTURER' COMMENT 'overwrite with updates' AFTER control_config;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS pos int NOT NULL DEFAULT '10' COMMENT 'Position for ui forms' AFTER id;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS control_id int NULL COMMENT 'control_id';
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS control_config text NOT NULL COMMENT 'Overwrite the type config';
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS is_primary_key smallint NOT NULL DEFAULT '0' COMMENT 'Primary KEY Col' AFTER is_virtual;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS formatter varchar(250) NULL COMMENT 'Formatter' AFTER control_id;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS is_read_only smallint NOT NULL DEFAULT '0' COMMENT '';
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS lookup_function_id int NULL COMMENT '' AFTER is_lookup ;
ALTER TABLE api_table_field ADD COLUMN IF NOT EXISTS referenced_value_field_name varchar(250) NULL COMMENT 'Field foir the lookup function (sum ...)' AFTER referenced_field_name;
ALTER TABLE api_table_field ADD CONSTRAINT `fr_api_table_field_lookup_function_id` FOREIGN KEY IF NOT EXISTS (lookup_function_id) REFERENCES api_table_field_lookup_function(id);

/* in allen datenbanken ausgerollt */
/*ALTER TABLE api_table_field ADD FOREIGN KEY IF NOT EXISTS (control_id) REFERENCES api_table_field_control(id);
ALTER TABLE api_table_field ADD FOREIGN KEY IF NOT EXISTS (provider_id) REFERENCES api_provider(id);*/


DROP TRIGGER IF EXISTS api_table_field_before_insert;
delimiter //
create trigger api_table_field_before_insert before insert on api_table_field
for each row
begin
   if (NEW.control_config is null or NEW.control_config='' ) then
      set NEW.control_config = '{}';
   end if;
end
//
delimiter ;

/* */

/* api_table_link */

/*CREATE TABLE IF NOT EXISTS api_table_link(
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique ID',
    name varchar(100) NOT NULL COMMENT 'Name from the link',
    table_id int NOT NULL COMMENT 'Left Table',
    table_field_id int NOT NULL COMMENT 'Left field',
    right_table_id int NOT NULL COMMENT '',
    right_table_field_id int NOT NULL COMMENT '',
    right_alias varchar(100) NOT NULL DEFAULT 'ALIAS' COMMENT 'Alias name for the right table',
    link_type varchar(10) NOT NULL DEFAULT 'INNER' COMMENT 'INNER,LEFT,RIGHT,CROSS',
    is_enabled smallint NOT NULL DEFAULT '0=NO 1=YES',
    FOREIGN KEY(table_id) REFERENCES api_table(id),
    FOREIGN KEY(right_table_id) REFERENCES api_table(id),
    FOREIGN KEY(table_field_id) REFERENCES api_table_field(id),
    FOREIGN KEY(right_table_field_id) REFERENCES api_table_field(id),
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;*/
/*  End api_table_link */

CREATE TABLE IF NOT EXISTS api_user (
    id int NOT NULL AUTO_INCREMENT,
    username varchar(100) NOT NULL,
    password varchar(100) NOT NULL,
    disabled smallint NOT NULL DEFAULT '0',
    is_admin smallint NOT NULL DEFAULT '0',
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    UNIQUE KEY(username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* Datensatzmety Typen */
CREATE TABLE IF NOT EXISTS api_record_meta_type(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(100) NOT NULL COMMENT '',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* description: what an entry of this type contains, for people and AI (docs/record-meta.md) */
ALTER TABLE api_record_meta_type ADD COLUMN IF NOT EXISTS description varchar(1000) NULL COMMENT 'what an entry of this type contains (for people and AI)' AFTER name;

/* allow_client_write: clients may write entries of this type (api_record_meta_set/_delete); NULL = not set yet, no */
ALTER TABLE api_record_meta_type ADD COLUMN IF NOT EXISTS allow_client_write smallint NULL COMMENT '-1: clients may write entries of this type' AFTER description;

INSERT IGNORE INTO api_record_meta_type(id, name) VALUES ('1','Erstellt am');
INSERT IGNORE INTO api_record_meta_type(id, name) VALUES ('2','Erstellt um');
INSERT IGNORE INTO api_record_meta_type(id, name) VALUES ('3','Erstellt durch');

INSERT IGNORE INTO api_record_meta_type(id, name) VALUES ('1000','Gelesen');
INSERT IGNORE INTO api_record_meta_type(id, name) VALUES ('1001','Lesen Bestätigt');

/* Letzter bekannter Stand zu einem Datensatz, als JSON in value_text (z. B. letzte MQTT-Meldungen zu einem Eintrag in api_mqtt_message_bus) */
INSERT IGNORE INTO api_record_meta_type(id, name) VALUES ('2000','Letzter Stand');

/*
Tabelle zum Speichern von Meta Daten zu einem Datensatz.
Die Daten können Global oder Benutzerbezogen hinterlegt werden.
Beispielsweise wird hier gespeichert, ab ein Benutzer den Datensatz gelesen hat.
*/
CREATE TABLE IF NOT EXISTS api_record_meta(
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique KEY',
    table_id int NOT NULL COMMENT 'table_id from api_table',
    foreign_sys_row_id varchar(50) NOT NULL COMMENT 'row_id from the foreign table',
    user_id int NULL COMMENT 'user_id IS NULL: All Users; otherwise user_id',
    meta_type_id int NOT NULL COMMENT 'Dimension',
    value_int int NULL DEFAULT '0' COMMENT 'Dimension integer value',
    value_str varchar(100) NULL COMMENT 'Dimension String value',
    value_text text NULL COMMENT 'Dimension Big Text value',
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    KEY idx_table_foreign_user (table_id, foreign_sys_row_id, user_id),
    UNIQUE KEY(foreign_sys_row_id, user_id, meta_type_id),
    FOREIGN KEY(meta_type_id) REFERENCES api_record_meta_type(id),
    FOREIGN KEY(user_id) REFERENCES api_user(id),
    FOREIGN KEY(table_id) REFERENCES api_table(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_record_meta ADD COLUMN IF NOT EXISTS foreign_sys_row_id varchar(50) NOT NULL COMMENT 'row_id from the foreign table' AFTER table_id;
/* Zeilen aus der Zeit vor foreign_sys_row_id verweisen auf keinen Datensatz und würden den UNIQUE KEY verhindern */
DELETE FROM api_record_meta WHERE foreign_sys_row_id='';
ALTER TABLE api_record_meta ADD INDEX IF NOT EXISTS idx_table_foreign_user (table_id, foreign_sys_row_id, user_id);
ALTER TABLE api_record_meta ADD UNIQUE INDEX IF NOT EXISTS foreign_sys_row_id (foreign_sys_row_id, user_id, meta_type_id);

/*
At most one entry per record, user and type, also for all users: a unique key ignores NULL in user_id,
therefore user_key (0 = all users). Stops with "Duplicate entry" if there are several general entries
(docs/record-meta.md): nothing is deleted here.
*/
ALTER TABLE api_record_meta ADD COLUMN IF NOT EXISTS user_key int AS (IFNULL(user_id, 0)) VIRTUAL COMMENT 'user_id, 0 = all users (only for the unique key)' AFTER user_id;
ALTER TABLE api_record_meta ADD UNIQUE INDEX IF NOT EXISTS unique_entry (foreign_sys_row_id, user_key, meta_type_id);

/* Ende Datensatzstatus */

CREATE TABLE IF NOT EXISTS api_user_apikey (
    id varchar(100) NOT NULL,
    user_id int NOT NULL,
    name varchar(50) NOT NULL,
    disabled smallint NOT NULL DEFAULT '0',
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    FOREIGN KEY(user_id) REFERENCES api_user(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_group (
    id int NOT NULL AUTO_INCREMENT,
    groupname varchar(100) NOT NULL,
    is_admin smallint NOT NULL DEFAULT '0',
    user_id int NULL COMMENT 'private group if user_id not is null',
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    FOREIGN KEY (user_id) REFERENCES api_user(id),
    CONSTRAINT `foreign_reference_api_group_user_id_api_user` FOREIGN KEY (user_id) REFERENCES api_user(id),
    PRIMARY KEY(id),
    UNIQUE KEY(groupname)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_group ADD COLUMN IF NOT EXISTS user_id int NULL COMMENT 'private group if user_id not is null' AFTER is_admin;
ALTER TABLE api_group ADD CONSTRAINT `foreign_reference_api_group_user_id_api_user` FOREIGN KEY IF NOT EXISTS (user_id) REFERENCES api_user(id);

ALTER TABLE api_group AUTO_INCREMENT=900000000;

CREATE TABLE IF NOT EXISTS api_user_group (
    id int NOT NULL AUTO_INCREMENT,
    user_id int NOT NULL,
    group_id int NOT NULL,
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    UNIQUE KEY(user_id,group_id),
    FOREIGN KEY(user_id) REFERENCES api_user(id),
    FOREIGN KEY(group_id) REFERENCES api_group(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;


CREATE TABLE IF NOT EXISTS api_group_permission(
    id int NOT NULL AUTO_INCREMENT,
    group_id int NOT NULL,
    table_id int NOT NULL,
    mode_create smallint NOT NULL DEFAULT '0',
    mode_read smallint NOT NULL DEFAULT '0',
    mode_update smallint NOT NULL DEFAULT '0',
    mode_delete smallint NOT NULL DEFAULT '0',
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    UNIQUE KEY(group_id, table_id),
    FOREIGN KEY(group_id) REFERENCES api_group(id),
    FOREIGN KEY(table_id) REFERENCES api_table(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_group_rec_permission_type(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE api_group_rec_permission_type AUTO_INCREMENT=900000000;

DROP TABLE IF EXISTS api_group_record_permission;
CREATE TABLE IF NOT EXISTS api_group_rec_permission(
    id int NOT NULL AUTO_INCREMENT,
    type_id int NOT NULL DEFAULT '1',
    group_id int NOT NULL COMMENT 'user group id',
    table_id int NOT NULL COMMENT 'table id',
    record_id_str varchar(50) NULL COMMENT 'string based recordid',
    record_id_int int NULL COMMENT 'integer based recordid',
    mode_read smallint NOT NULL DEFAULT '0' COMMENT 'read',
    mode_update smallint NOT NULL DEFAULT '0' COMMENT 'update',
    mode_delete smallint NOT NULL DEFAULT '0' COMMENT 'delete',
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    FOREIGN KEY(group_id) REFERENCES api_group(id),
    FOREIGN KEY(table_id) REFERENCES api_table(id),
    FOREIGN KEY(type_id) REFERENCES api_group_rec_permission_type(id),
    UNIQUE KEY(group_id, table_id, record_id_str),
    UNIQUE KEY(group_id, table_id, record_id_int)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS api_session (
    id varchar(100) NOT NULL,
    user_id int NOT NULL,
    session_values text NOT NULL,
    created_on datetime NOT NULL DEFAULT current_timestamp,
    last_access_on datetime NOT NULL DEFAULT current_timestamp,
    disabled smallint NOT NULL DEFAULT '0',
    PRIMARY KEY(id),
    FOREIGN KEY(user_id) REFERENCES api_user(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;


CREATE TABLE IF NOT EXISTS api_event_type(
    id varchar(50) NOT NULL,
    name varchar(50) NOT NULL,
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    UNIQUE KEY (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_event_handler_status(
    id varchar(10) NOT NULL,
    name varchar(50) NOT NULL,
    is_running smallint NOT NULL DEFAULT '0',
    is_waiting smallint NOT NULL DEFAULT '0',
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    UNIQUE KEY (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_event_handler (
    id int NOT NULL AUTO_INCREMENT,
    plugin_module_name varchar(500) NOT NULL COMMENT 'Namespace to the register function',
    publisher varchar(250) NOT NULL COMMENT 'Tablename or publisher of the event',
    event varchar(250) NOT NULL COMMENT 'name of trigger like insert or update',
    type varchar(50) NOT NULL,
    sorting int NOT NULL DEFAULT '100' COMMENT 'Sorting',
    solution_id int NOT NULL DEFAULT '1',
    run_async smallint NOT NULL DEFAULT '0' COMMENT '-1: run async 0=not async',
    run_queue smallint NOT NULL DEFAULT '0' COMMENT '-1: enabled 0=disabled run via timerservice',
    is_enabled smallint NOT NULL DEFAULT '-1' COMMENT '-1: enabled 0=disabled',
    status_id varchar(10) NULL COMMENT 'Waitung or Running only for single instance',
    is_single_instance smallint NOT NULL DEFAULT '0' COMMENT 'Can only execute one per time',
    config text NULL COMMENT 'locale event handler config',
    inline_code text NULL COMMENT 'inline python code to execute',
    FOREIGN KEY (solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    FOREIGN KEY(type) REFERENCES api_event_type(id),
    FOREIGN KEY(status_id) REFERENCES api_event_handler_status(id),
    INDEX (publisher, event),
    INDEX (publisher, event, type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
-- Own handlers get ids from 900000000 on. basedata.sql inserts the core handlers with fixed
-- low ids (INSERT IGNORE). Without this, handlers inserted without id (e.g. the MCP actions)
-- take these ids in a new database first and the fixed rows are skipped.
ALTER TABLE api_event_handler AUTO_INCREMENT=900000000;

ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS run_async smallint NOT NULL DEFAULT '0' COMMENT '-1: run async 0=not async' AFTER solution_id;
ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS is_enabled smallint NOT NULL DEFAULT '-1' COMMENT '-1: enabled 0=disabled' AFTER run_async;
ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS run_queue smallint NOT NULL DEFAULT '0' COMMENT '-1: enabled 0=disabled run via timerservice' AFTER run_async;
ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS run_async smallint NOT NULL default '0' COMMENT '-1: run async 0=not async' AFTER solution_id;
ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS config text NULL COMMENT 'locale event handler config' AFTER is_enabled;
ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS inline_code text NULL COMMENT 'inline python code to execute' AFTER config;

ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS status_id varchar(10) NULL COMMENT 'Waitung or Running only for single instance' AFTER is_enabled;
ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS is_single_instance smallint NOT NULL DEFAULT '0' COMMENT 'Can only execute one per time' AFTER status_id;
ALTER TABLE api_event_handler ADD CONSTRAINT `event_handler_event_handler_status` FOREIGN KEY IF NOT EXISTS (status_id) REFERENCES api_event_handler_status(id);


/* Table actions: record based actions for any client (docs/table-actions.md) */
-- disabled: install.sh can run more than once, the drop deleted all rows on every run
-- DROP TABLE IF EXISTS api_table_action;
CREATE TABLE IF NOT EXISTS api_table_action(
    id int NOT NULL AUTO_INCREMENT,
    table_id int NOT NULL,
    name varchar(50) NOT NULL COMMENT 'technical key, unique per table, used by clients',
    label varchar(100) NOT NULL DEFAULT '' COMMENT 'display text',
    description varchar(250) NULL COMMENT 'what the action does (tooltip, ai)',
    action varchar(250) NOT NULL DEFAULT '' COMMENT 'action (publisher in api_event_handler)',
    input text NULL COMMENT 'static json object, merged into params[input] of the action',
    permission varchar(10) NOT NULL DEFAULT 'read' COMMENT 'right the caller needs on the table: read or update',
    accept_client_data smallint NOT NULL DEFAULT '0' COMMENT '-1: the client may send its data (e.g. the fields of the form) as client_data',
    position int NOT NULL DEFAULT '100',
    is_enabled smallint NOT NULL DEFAULT '-1',
    solution_id int NOT NULL DEFAULT '1',
    PRIMARY KEY(id),
    UNIQUE KEY api_table_action_name (table_id,name),
    CONSTRAINT api_table_action_table FOREIGN KEY (table_id) REFERENCES api_table(id),
    CONSTRAINT api_table_action_solution FOREIGN KEY (solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_table_action AUTO_INCREMENT=900000000;
ALTER TABLE api_table_action ADD COLUMN IF NOT EXISTS label varchar(100) NOT NULL DEFAULT '' COMMENT 'display text' AFTER name;
ALTER TABLE api_table_action ADD COLUMN IF NOT EXISTS description varchar(250) NULL COMMENT 'what the action does (tooltip, ai)' AFTER label;
ALTER TABLE api_table_action ADD COLUMN IF NOT EXISTS action varchar(250) NOT NULL DEFAULT '' COMMENT 'action (publisher in api_event_handler)' AFTER description;
ALTER TABLE api_table_action ADD COLUMN IF NOT EXISTS input text NULL COMMENT 'static json object, merged into params[input] of the action' AFTER action;
ALTER TABLE api_table_action ADD COLUMN IF NOT EXISTS permission varchar(10) NOT NULL DEFAULT 'read' COMMENT 'right the caller needs on the table: read or update' AFTER input;
ALTER TABLE api_table_action ADD COLUMN IF NOT EXISTS is_enabled smallint NOT NULL DEFAULT '-1' AFTER position;
ALTER TABLE api_table_action ADD COLUMN IF NOT EXISTS solution_id int NOT NULL DEFAULT '1' AFTER is_enabled;
UPDATE api_table_action SET label=name WHERE label='';

/*
accept_client_data (docs/table-actions.md): added once, the example 'echo' on api_user
(basedata.sql) gets it switched on only then, later changes stay.
*/
DROP PROCEDURE IF EXISTS api_proc_table_action_client_data;
delimiter //
CREATE PROCEDURE api_proc_table_action_client_data()
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
            WHERE table_schema=DATABASE() AND table_name='api_table_action' AND column_name='accept_client_data') THEN
        ALTER TABLE api_table_action ADD COLUMN accept_client_data smallint NOT NULL DEFAULT '0'
            COMMENT '-1: the client may send its data (e.g. the fields of the form) as client_data' AFTER permission;
        UPDATE api_table_action SET accept_client_data=-1 WHERE table_id=2 AND name='echo' AND action='api_table_action_demo';
    END IF;
END//
delimiter ;
CALL api_proc_table_action_client_data();
DROP PROCEDURE IF EXISTS api_proc_table_action_client_data;

/*
Earlier versions pointed to a handler (event_handler_id) instead of an action:
existing rows get the publisher of that handler, then the column is dropped.
*/
DROP PROCEDURE IF EXISTS api_proc_table_action_migrate;
delimiter //
CREATE PROCEDURE api_proc_table_action_migrate()
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
            WHERE table_schema=DATABASE() AND table_name='api_table_action' AND column_name='event_handler_id') THEN
        SET @sql='UPDATE api_table_action a INNER JOIN api_event_handler h ON h.id=a.event_handler_id SET a.action=h.publisher WHERE a.action=\'\'';
        PREPARE stmt FROM @sql;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
        ALTER TABLE api_table_action DROP COLUMN event_handler_id;
    END IF;
END//
delimiter ;
CALL api_proc_table_action_migrate();
DROP PROCEDURE IF EXISTS api_proc_table_action_migrate;

ALTER TABLE api_table_action ADD UNIQUE KEY IF NOT EXISTS api_table_action_name (table_id,name);
ALTER TABLE api_table_action ADD CONSTRAINT api_table_action_table FOREIGN KEY IF NOT EXISTS (table_id) REFERENCES api_table(id);
ALTER TABLE api_table_action ADD CONSTRAINT api_table_action_solution FOREIGN KEY IF NOT EXISTS (solution_id) REFERENCES api_solution(id);
/* End table actions */


CREATE TABLE IF NOT EXISTS api_process_log_status(
    id int NOT NULL,
    name varchar(100) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- disabled: install.sh can run more than once, the drop deleted the process log on every run
-- (and requests running at the same time failed with "table doesn't exist")
-- DROP TABLE IF EXISTS api_process_log;

CREATE TABLE IF NOT EXISTS api_process_log (
    id varchar(36) NOT NULL,
    created_on datetime NOT NULL DEFAULT current_timestamp,
    status_id int NOT NULL DEFAULT '0'  COMMENT '0=pending 10=ok 20=Error 30=Timeout',
    status_info text NULL COMMENT 'Status info set by the plugin',
    error_text text NULL COMMENT 'in case of an exception',
    response_code int NULL COMMENT 'HTTP Code',
    request_msg longtext NULL COMMENT 'HTTP Request body',
    response_msg text NULL COMMENT '',
    response_on datetime NULL COMMENT 'Response on',
    config text NULL COMMENT 'Locale config from api_event_handler',
    event_handler_id int NOT NULL COMMENT 'Event handler id',
    run_async smallint NOT NULL DEFAULT '0',
    retries int NOT NULL default '0' COMMENT 'Number of retries in case of async processes',
    last_retry_on datetime NULL,
    PRIMARY KEY(id),
    FOREIGN KEY(status_id) REFERENCES api_process_log_status(id),
    CONSTRAINT api_process_log_event_handler FOREIGN KEY(event_handler_id) REFERENCES api_event_handler(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

/* Bugfixing api_process_log */
ALTER TABLE api_process_log MODIFY request_msg LONGTEXT;
ALTER TABLE api_process_log ADD COLUMN IF NOT EXISTS status_info text NULL COMMENT 'Status info set by the plugin' AFTER status_id;

/*
Deleting an event handler deletes its entries in api_process_log (ON DELETE CASCADE).
Solutions delete and recreate their handlers on every import (docs/solutions.md);
without cascade the running services write new entries between the two deletes
and the import fails. Existing instances: replace the foreign key once.
*/
DROP PROCEDURE IF EXISTS api_proc_process_log_cascade;
delimiter //
CREATE PROCEDURE api_proc_process_log_cascade()
BEGIN
    DECLARE fk_name varchar(64) DEFAULT NULL;

    drop_loop: LOOP
        SET fk_name=NULL;
        SELECT r.constraint_name INTO fk_name
            FROM information_schema.referential_constraints r
            INNER JOIN information_schema.key_column_usage k
                ON k.constraint_schema=r.constraint_schema AND k.constraint_name=r.constraint_name
                AND k.table_name=r.table_name
            WHERE r.constraint_schema=DATABASE() AND r.table_name='api_process_log'
                AND r.referenced_table_name='api_event_handler' AND k.column_name='event_handler_id'
                AND r.delete_rule<>'CASCADE'
            LIMIT 1;
        IF fk_name IS NULL THEN
            LEAVE drop_loop;
        END IF;
        SET @sql=CONCAT('ALTER TABLE api_process_log DROP FOREIGN KEY `', fk_name, '`');
        PREPARE stmt FROM @sql;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END LOOP;

    IF NOT EXISTS (SELECT 1 FROM information_schema.referential_constraints
            WHERE constraint_schema=DATABASE() AND table_name='api_process_log'
                AND referenced_table_name='api_event_handler' AND delete_rule='CASCADE') THEN
        ALTER TABLE api_process_log ADD CONSTRAINT api_process_log_event_handler
            FOREIGN KEY (event_handler_id) REFERENCES api_event_handler(id) ON DELETE CASCADE;
    END IF;
END//
delimiter ;
call api_proc_process_log_cascade();
DROP PROCEDURE IF EXISTS api_proc_process_log_cascade;

/* Job id and result of async actions (docs/process-result.md, 5) */
ALTER TABLE api_process_log
    ADD COLUMN IF NOT EXISTS output_msg longtext NULL COMMENT 'params[output] of async action runs' AFTER response_msg,
    ADD COLUMN IF NOT EXISTS public_error_text varchar(1000) NULL COMMENT 'error text the caller of an async action may see' AFTER error_text,
    ADD COLUMN IF NOT EXISTS user_id int NULL COMMENT 'caller of an async action';
ALTER TABLE api_process_log
    ADD CONSTRAINT api_process_log_user FOREIGN KEY IF NOT EXISTS (user_id) REFERENCES api_user(id) ON DELETE SET NULL;
ALTER TABLE api_process_log
    MODIFY status_id int NOT NULL DEFAULT '0' COMMENT '0=Pending 5=Worker (running, queue) 10=Success 20=Error 30=Timeout';

/* Transcript of an agent run (docs/ai-agent.md, 4.10) */
ALTER TABLE api_process_log
    ADD COLUMN IF NOT EXISTS ai_transcript longtext NULL COMMENT 'transcript of an agent run (json)' AFTER output_msg;

/* Bugfixing api_process_log */


CREATE TABLE IF NOT EXISTS api_audit_log(
    id INT NOT NULL AUTO_INCREMENT,
    type varchar(50) NOT NULL,
    record_id varchar(250) NOT NULL,
    table_name varchar(250) NOT NULL,
    field_name varchar(250) NOT NULL,
    old_value text NULL,
    value text NULL,
    modified_on datetime NOT NULL,
    modified_by int NOT NULL,
    PRIMARY KEY(id),
    INDEX (table_name,record_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;


CREATE TABLE IF NOT EXISTS api_file_import_definition(
    id varchar(50) NOT NULL,
    name varchar(100) NOT NULL,
    file_type varchar(50) NOT NULL DEFAULT 'CSV',
    charset varchar(50) NOT NULL DEFAULT 'UTF-8',
    col_seperator varchar(10) NOT NULL DEFAULT ';',
    row_seperator varchar(10) NOT NULL DEFAULT '\n',
    col_header smallint NOT NULL DEFAULT '-1',
    root_node varchar(50) NOT NULL DEFAULT 'ROOT' COMMENT 'For XML files',
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;


/* portal */

CREATE TABLE IF NOT EXISTS api_portal(
    id varchar(50) NOT NULL,
    name varchar(100) NOT NULL,
    solution_id int NOT NULL,
    template text NULL,
    PRIMARY KEY(id),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_portal ADD COLUMN IF NOT EXISTS name varchar(100);
ALTER TABLE api_portal ADD COLUMN IF NOT EXISTS solution_id int NOT NULL;
ALTER TABLE api_portal ADD COLUMN IF NOT EXISTS template text NULL;
ALTER TABLE api_portal ADD FOREIGN KEY IF NOT EXISTS (solution_id) REFERENCES api_solution(id);


CREATE TABLE IF NOT EXISTS api_portal_host(
    id int NOT NULL AUTO_INCREMENT,
    host varchar(250) NOT NULL,
    portal_id varchar(50) NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(host),
    FOREIGN KEY(portal_id) REFERENCES api_portal(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;


CREATE TABLE IF NOT EXISTS api_portal_content_type(
    id int NOT NULL,
    name varchar(50) NOT NULL,
    solution_id int NOT NULL,
    PRIMARY KEY(id),
    created_on datetime NOT NULL DEFAULT current_timestamp,
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_portal_content(
    id int NOT NULL AUTO_INCREMENT,
    portal_id varchar(100) NOT NULL,
    name varchar(50) NOT NULL,
    title varchar(250) NOT NULL,
    file_path text NULL,
    type_id int NOT NULL,
    content text NULL COMMENT 'Please fill here your page content',
    is_active smallint NOT NULL DEFAULT '-1',
    solution_id int NOT NULL,
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id),
    FOREIGN KEY(type_id) REFERENCES api_portal_content_type(id),
    FOREIGN KEY(portal_id) REFERENCES api_portal(id),
    UNIQUE KEY(name,portal_id,type_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_portal_content AUTO_INCREMENT=1000000;

ALTER TABLE api_portal_content ADD COLUMN IF NOT EXISTS is_active smallint NOT NULL DEFAULT '-1' AFTER content;
ALTER TABLE api_portal_content ADD COLUMN IF NOT EXISTS title varchar(250) NOT NULL AFTER name;
ALTER TABLE api_portal_content ADD COLUMN IF NOT EXISTS file_path text NULL AFTER title;

/* end portal */


CREATE TABLE IF NOT EXISTS api_table_view_type(
    id varchar(10) NOT NULL,
    name varchar(50) NOT NULL,
    solution_id int NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_table_view(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(100) NOT NULL DEFAULT '<NEW>' COMMENT '',
    type_id varchar(10) NOT NULL COMMENT 'LISTVIEW,SELECTVIEW,FORMVIEW',
    table_id int NOT NULL COMMENT '',
    id_field_name varchar(50) NOT NULL COMMENT '',
    fetch_xml text NOT NULL COMMENT '',
    columns text NULL COMMENT 'List columns (JSON)' COMMENT '',
    solution_id int NOT NULL COMMENT '',
    PRIMARY KEY(id),
    UNIQUE KEY(table_id, type_id, name),
    FOREIGN KEY(table_id) REFERENCES api_table(id),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id),
    FOREIGN KEY(type_id) REFERENCES api_table_view_type(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_table_view ADD column IF NOT EXISTS columns text NULL COMMENT 'List columns (JSON)' AFTER fetch_xml;

/*
App Management
 */
CREATE TABLE IF NOT EXISTS api_ui_app(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(50) NOT NULL,
    description text NULL,
    home_url varchar(1000) NULL,
    solution_id int NOT NULL,
    PRIMARY KEY(id),
    UNIQUE KEY(name),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_ui_app AUTO_INCREMENT=1000000;

CREATE TABLE IF NOT EXISTS api_ui_app_nav_item_type(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(50) NOT NULL,
    solution_id int NOT NULL,
    PRIMARY KEY(id),
    FOREIGN KEY (solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_ui_app_nav_item_type AUTO_INCREMENT=1000000;

CREATE TABLE IF NOT EXISTS api_ui_app_nav_item(
    id int NOT NULL,
    name varchar(50) NOT NULL,
    table_alias varchar(250) NULL COMMENT '',
    url varchar(1000) NOT NULL COMMENT 'Only the URL without querystring',
    query_string varchar(1000) NULL COMMENT 'Here only query_string args',
    app_id int NOT NULL,
    type_id int NOT NULL,
    solution_id int NOT NULL,
    PRIMARY KEY(id),
    FOREIGN KEY (app_id) REFERENCES api_ui_app(id),
    FOREIGN KEY (type_id) REFERENCES api_ui_app_nav_item_type(id),
    FOREIGN KEY (solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_ui_app_nav_item AUTO_INCREMENT=1000000;
ALTER TABLE api_ui_app_nav_item ADD COLUMN IF NOT EXISTS table_alias varchar(250) NULL COMMENT '' AFTER name;


CREATE TABLE IF NOT EXISTS api_permission_log(
    id int NOT NULL AUTO_INCREMENT,
    log_type nvarchar(50) NOT NULL,
    table_name varchar(250) NULL,
    table_alias varchar(250) NULL,
    username varchar(100) NOT NULL,
    mode varchar(50) NOT NULL,
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;


/*
End APP
*/

CREATE TABLE IF NOT EXISTS api_file(
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique ID',
    name varchar(100) NOT NULL COMMENT 'Unique name',
    size int NOT NULL DEFAULT '0',
    mime_type varchar(100) NOT NULL,
    path text NOT NULL COMMENT '',
    path_hash varchar(128) NOT NULL COMMENT '',
    description text NULL,
    file LONGBLOB NULL COMMENT 'BLOB data',
    text LONGTEXT NULL COMMENT 'Text based blob data',
    mode varchar(10) NOT NULL DEFAULT 'file' COMMENT 'file, text',
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    UNIQUE KEY(path_hash),
    INDEX(name),
    INDEX(path_hash)
)ENGINE=InnoDB DEFAULT CHARSET=utf8;

ALTER TABLE api_file MODIFY COLUMN file LONGBLOB NULL COMMENT 'Binary blob data';
ALTER TABLE api_file ADD COLUMN IF NOT EXISTS text LONGTEXT NULL COMMENT 'Text based blob data' AFTER file;
ALTER TABLE api_file ADD COLUMN IF NOT EXISTS mode varchar(10) NOT NULL DEFAULT 'file' COMMENT 'file, text' after text;

DROP TRIGGER IF EXISTS api_file_before_insert;
DROP TRIGGER IF EXISTS api_file_before_update;
delimiter //
create trigger api_file_before_insert before insert on api_file
for each row
begin
   if (NEW.path_hash is null or NEW.path_hash='' ) then
      set NEW.path_hash=password(NEW.path);
   end if;
end
//
delimiter ;

delimiter //
create trigger api_file_before_update before update on api_file
for each row
begin
    set NEW.path_hash=password(NEW.path);
end
//
delimiter ;




CREATE TABLE IF NOT EXISTS api_setting (
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique ID',
    setting varchar(250) NOT NULL,
    value varchar(250) NOT NULL,
    description varchar(250) NOT NULL,
    solution_id int NOT NULL DEFAULT'1',
    FOREIGN KEY(solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    UNIQUE KEY(setting)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_setting AUTO_INCREMENT=900000000;
-- description was varchar(50): longer texts were cut without an error
ALTER TABLE api_setting MODIFY COLUMN description varchar(250) NOT NULL;

CREATE TABLE IF NOT EXISTS api_mqtt_message_bus(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    topic varchar(500) NOT NULL COMMENT '',
    regex varchar(500) NOT NULL COMMENT '',
    alias varchar(500) NULL COMMENT '',
    is_enabled smallint NOT NULL DEFAULT '-1' COMMENT '',
    solution_id int NOT NULL DEFAULT'1',
    FOREIGN KEY(solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_mqtt_message_bus AUTO_INCREMENT=900000000;

/* MQTT broker profiles (docs/mqtt-relay.md) */
CREATE TABLE IF NOT EXISTS api_mqtt_broker(
    id varchar(20) NOT NULL COMMENT 'profile name, e.g. default, relay',
    name varchar(50) NOT NULL,
    host varchar(250) NOT NULL,
    port int NOT NULL DEFAULT '1883',
    use_tls smallint NOT NULL DEFAULT '0' COMMENT '-1: TLS with certificate check',
    ca_file varchar(250) NULL COMMENT 'own CA, empty: CA certificates of the system',
    username varchar(100) NULL,
    password varchar(250) NULL COMMENT 'admins only, no audit log',
    client_id varchar(100) NULL COMMENT 'for msgservice, empty: random',
    clean_session smallint NOT NULL DEFAULT '-1' COMMENT '0: persistent session',
    keepalive int NOT NULL DEFAULT '60',
    qos smallint NOT NULL DEFAULT '0' COMMENT 'default for subscriptions and publish',
    run_as_user_id int NULL COMMENT 'user of the msgservice plugins of this broker, empty: system',
    status_topic varchar(250) NULL COMMENT 'presence, e.g. restapi/relay/$instance/status, empty: none',
    is_enabled smallint NOT NULL DEFAULT '-1',
    solution_id int NOT NULL DEFAULT '1',
    PRIMARY KEY(id),
    FOREIGN KEY(run_as_user_id) REFERENCES api_user(id),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- Profile default from the old settings mqtt.* (they stay for now). An empty host is
-- filled again from the settings on every run of install.sh.
INSERT IGNORE INTO api_mqtt_broker (id,name,host,port,username,password)
    SELECT 'default','Standard',
        COALESCE((SELECT value FROM api_setting WHERE setting='mqtt.host'),''),
        COALESCE(CAST(NULLIF((SELECT value FROM api_setting WHERE setting='mqtt.port'),'') AS INTEGER),1883),
        (SELECT value FROM api_setting WHERE setting='mqtt.username'),
        (SELECT value FROM api_setting WHERE setting='mqtt.password');
UPDATE api_mqtt_broker SET
        host=(SELECT value FROM api_setting WHERE setting='mqtt.host'),
        port=COALESCE(CAST(NULLIF((SELECT value FROM api_setting WHERE setting='mqtt.port'),'') AS INTEGER),1883),
        username=(SELECT value FROM api_setting WHERE setting='mqtt.username'),
        password=(SELECT value FROM api_setting WHERE setting='mqtt.password')
    WHERE id='default' AND host='' AND COALESCE((SELECT value FROM api_setting WHERE setting='mqtt.host'),'')<>'';

ALTER TABLE api_mqtt_message_bus ADD COLUMN IF NOT EXISTS broker_id varchar(20) NOT NULL DEFAULT 'default' AFTER alias;
ALTER TABLE api_mqtt_message_bus ADD CONSTRAINT fk_api_mqtt_message_bus_broker
    FOREIGN KEY IF NOT EXISTS (broker_id) REFERENCES api_mqtt_broker(id);
ALTER TABLE api_mqtt_message_bus ADD COLUMN IF NOT EXISTS payload_regex varchar(500) NULL COMMENT 'Only messages whose payload matches, empty: all' AFTER regex;
ALTER TABLE api_mqtt_message_bus ADD COLUMN IF NOT EXISTS description text NULL COMMENT 'What the entry does and what it filters (for people and ai)' AFTER payload_regex;

-- Permission carrier for remote actions without a matching table (docs/mqtt-relay.md, 12)
CREATE TABLE IF NOT EXISTS remote_action_permission(
    id int NOT NULL,
    name varchar(100) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
/* End MQTT broker profiles */

/* Schedules with cron (docs/core-ai-preparation.md, 5) */
CREATE TABLE IF NOT EXISTS api_schedule(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(100) NOT NULL,
    cron varchar(100) NOT NULL COMMENT 'cron expression (5 fields) in the time zone core.scheduler.timezone, or $sunrise/$sunset[+-minutes]',
    action varchar(250) NOT NULL COMMENT 'action (publisher in api_event_handler)',
    input text NULL COMMENT 'json object for params[input] of the action',
    min_interval_minutes int NULL COMMENT 'smallest allowed distance of two dates, NULL: no limit',
    run_once smallint NOT NULL DEFAULT '0' COMMENT '-1: run at the next date only, then is_enabled=0',
    owner_id int NULL COMMENT 'creator, caller of async runs',
    last_run_on datetime NULL COMMENT 'latest started date (local time), set by api_scheduler',
    next_run_on datetime NULL COMMENT 'next date (local time), display only',
    is_enabled smallint NOT NULL DEFAULT '-1',
    solution_id int NOT NULL DEFAULT '1',
    PRIMARY KEY(id),
    UNIQUE KEY(name),
    FOREIGN KEY(owner_id) REFERENCES api_user(id),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_schedule AUTO_INCREMENT=900000000;
ALTER TABLE api_schedule ADD COLUMN IF NOT EXISTS run_once smallint NOT NULL DEFAULT '0' COMMENT '-1: run at the next date only, then is_enabled=0' AFTER min_interval_minutes;
/* End schedules */

/* EMail */
--ALTER TABLE api_file DROP FOREIGN KEY IF EXISTS foreign_reference_api_email;
--DROP TABLE IF EXISTS api_email_header;
--DROP TABLE IF EXISTS api_email_part;
--DROP TABLE IF EXISTS api_email;


CREATE TABLE IF NOT EXISTS api_email_mailbox_type(
    id varchar(10) NOT NULL COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE api_email_mailbox_type AUTO_INCREMENT=900000000;

CREATE TABLE IF NOT EXISTS api_email_mailbox(
    id varchar(10) NOT NULL COMMENT '',
    name varchar(100) NOT NULL COMMENT '',
    type_id varchar(10) NOT NULL COMMENT '',
    username varchar(100) NOT NULL COMMENT '',
    password varchar(100) NOT NULL COMMENT '',
    imap_folder varchar(250) NULL DEFAULT 'INBOX' COMMENT '',
    imap_server varchar(250) NULL COMMENT '',
    imap_imported_folder varchar(250) NULL COMMENT 'Copy the mail to target folder after import',
    imap_error_folder varchar(25) NULL COMMENT 'Copy all doublets (message_id) in this folder',
    imap_delete smallint NOT NULL DEFAULT '0' COMMENT 'Delete mail after import',
    imap_port int NULL DEFAULT '993',
    smtp_server varchar(250) NULL COMMENT '',
    smtp_port int NULL DEFAULT '587',
    is_enabled smallint NOT NULL DEFAULT'-1' COMMENT '',
    PRIMARY KEY(id),
    FOREIGN KEY(type_id) REFERENCES api_email_mailbox_type(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS api_email(
    id int NOT NULL AUTO_INCREMENT,
    mailbox_id varchar(10) NOT NULL,
    message_id varchar(250) NULL COMMENT 'in case of outgoing mail null',
    message_uid int NULL COMMENT 'uid from imap server',
    message_from varchar(250) NOT NULL,
    message_to text NULL,
    folder varchar(250) NOT NULL,
    subject text NULL,
    content_type varchar(100) NULL,
    body longtext NULL,
    spam_level varchar(50) NULL,
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    FOREIGN KEY(mailbox_id) REFERENCES api_email_mailbox(id),
    UNIQUE KEY (mailbox_id, message_id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS api_email_part(
    id int NOT NULL AUTO_INCREMENT,
    email_id int not NULL,
    content_type varchar(100) NULL,
    content_disposition varchar(50) NULL,
    body longtext NULL,
    created_on datetime NOT NULL DEFAULT current_timestamp,
    PRIMARY KEY(id),
    FOREIGN KEY(email_id) REFERENCES api_email(id) ON DELETE CASCADE
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS api_email_header(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    email_id int NOT NULL COMMENT '',
    header_key varchar(50) NOT NULL COMMENT '',
    header_value text NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT current_timestamp,
    FOREIGN KEY(email_id) REFERENCES api_email(id) ON DELETE CASCADE,
    PRIMARY KEY(id)
)ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


ALTER TABLE api_file ADD column IF NOT EXISTS email_id int NULL COMMENT 'unique id from the email' AFTER file;
ALTER TABLE api_file ADD CONSTRAINT `foreign_reference_api_email` FOREIGN KEY IF NOT EXISTS (email_id) REFERENCES api_email(id) ON DELETE CASCADE;
/* end EMail */

/*
DROP TABLE IF EXISTS api_activity;
DROP TABLE IF EXISTS api_activity_type;
DROP TABLE IF EXISTS api_activity_status;
DROP TABLE IF EXISTS api_activity_lane;
DROP TABLE IF EXISTS api_activity_board;
DROP TABLE IF EXISTS api_record_reference;
DROP TABLE IF EXISTS api_activity_effort_unit;
*/

CREATE TABLE IF NOT EXISTS api_activity_type(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE api_activity_type AUTO_INCREMENT=900000000;

CREATE TABLE IF NOT EXISTS api_activity_status(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE api_activity_status AUTO_INCREMENT=900000000;

CREATE TABLE IF NOT EXISTS api_activity_board(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE api_activity_board AUTO_INCREMENT=900000000;

CREATE TABLE IF NOT EXISTS api_activity_lane(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    board_id int NOT NULL COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    position int NOT NULL DEFAULT '1000' COMMENT '',    
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id),
    CONSTRAINT `foreign_reference_api_activity_lane_board` FOREIGN KEY(board_id) REFERENCES api_activity_board(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE api_activity_lane AUTO_INCREMENT=900000000;

CREATE TABLE IF NOT EXISTS api_activity_effort_unit(
    id varchar(10) NOT NULL COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    minutes decimal(15,4) NOT NULL DEFAULT '1' COMMENT '',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE api_activity_effort_unit ADD COLUMN IF NOT EXISTS minutes decimal(15,4) NOT NULL DEFAULT '1' COMMENT '';

CREATE TABLE IF NOT EXISTS api_activity_app(
    id varchar(50) NOT NULL COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS api_activity(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    type_id int NOT NULL DEFAULT '1' COMMENT '', 
    board_id int NOT NULL DEFAULT '1' COMMENT '',
    lane_id int NOT NULL DEFAULT '1' COMMENT '',
    status_id int NOT NULL DEFAULT '1' COMMENT '',
    subject varchar(500) NULL COMMENT '',
    msg_text LONGTEXT NULL COMMENT '',
    planned_effort int NOT NULL DEFAULT '0' COMMENT '',
    planned_effort_minutes int NOT NULL DEFAULT '0' COMMENT '',
    actual_effort int NOT NULL DEFAULT '0' COMMENT '',
    actual_effort_minutes int NOT NULL DEFAULT '0' COMMENT '',
    effort_unit_id varchar(10) NOT NULL DEFAULT 'day' COMMENT '',
    due_date datetime NULL COMMENT '',
    tag varchar(250) NULL COMMENT '',
    external_note_reference int NULL COMMENT 'Nextcloud Notes ID',
    external_app_id varchar(50) NULL COMMENT 'NEXTCLOUD',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id, status_id),
    INDEX `index_api_activity_tag` (tag, status_id),
    CONSTRAINT `foreign_reference_api_activity_status_id` FOREIGN KEY(status_id) REFERENCES api_activity_status(id),
    CONSTRAINT `foreign_reference_api_activity_type_id` FOREIGN KEY(type_id) REFERENCES api_activity_type(id),
    CONSTRAINT `foreign_reference_api_activity_board_id` FOREIGN KEY(board_id) REFERENCES api_activity_board(id),
    CONSTRAINT `foreign_reference_api_activity_lane_id` FOREIGN KEY(lane_id) REFERENCES api_activity_lane(id),
    CONSTRAINT `foreign_reference_api_activity_effort_unit_id` FOREIGN KEY(effort_unit_id) REFERENCES api_activity_effort_unit(id),
    CONSTRAINT `foreign_reference_api_activity_app_id` FOREIGN KEY(external_app_id) REFERENCES api_activity_app(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE api_activity ADD INDEX IF NOT EXISTS `index_api_activity_tag` (tag);
ALTER TABLE api_activity ADD COLUMN IF NOT EXISTS planned_effort_minutes int NOT NULL DEFAULT '0' COMMENT '' AFTER planned_effort;
ALTER TABLE api_activity ADD COLUMN IF NOT EXISTS actual_effort_minutes int NOT NULL DEFAULT '0' COMMENT '' AFTER actual_effort;
ALTER TABLE api_activity ADD COLUMN IF NOT EXISTS external_note_reference int NULL COMMENT 'Nextcloud Notes ID' AFTER tag;
ALTER TABLE api_activity ADD COLUMN IF NOT EXISTS external_app_id varchar(50) NULL COMMENT 'NEXTCLOUD' AFTER external_note_reference;
ALTER TABLE api_activity ADD FOREIGN KEY IF NOT EXISTS `foreign_reference_api_activity_app_id` (external_app_id) REFERENCES api_activity_app(id);

CREATE TABLE IF NOT EXISTS api_record_reference(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    name varchar(50) NOT NULL DEFAULT '<NEW REFERENCE>' COMMENT '',
    table_id int NOT NULL COMMENT '',
    record_id int NULL COMMENT '',
    record_id_str varchar(50) NULL COMMENT '',
    ref_table_id int NOT NULL COMMENT '',
    ref_record_id int NULL COMMENT '',
    ref_record_id_str varchar(50) NULL COMMENT '',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id),
    UNIQUE KEY(table_id, record_id, ref_table_id, ref_record_id),
    UNIQUE KEY(table_id, record_id_str, ref_table_id, ref_record_id_str),
    CONSTRAINT `foreign_reference_api_record_reference_table_id` FOREIGN KEY(table_id) REFERENCES api_table(id),
    CONSTRAINT `foreign_reference_api_record_reference_ref_table_id` FOREIGN KEY(ref_table_id) REFERENCES api_table(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS api_currency(
    id int NOT NULL AUTO_INCREMENT COMMENT '',
    iso_code varchar(10) NOT NULL COMMENT '',
    numeric_code varchar(10) NOT NULL COMMENT '',
    name varchar(50) NOT NULL COMMENT '',
    symbol varchar(10) NOT NULL COMMENT '',
    exchange_rate decimal(15,6) NOT NULL DEFAULT '1' COMMENT 'Exchange rate to your base currency',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    PRIMARY KEY(id),
    UNIQUE KEY(iso_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE api_currency AUTO_INCREMENT=900000000;

/*
HTTP Header for API and other Services
*/
CREATE TABLE IF NOT EXISTS api_http_header_scope(
    id int NOT NULL,
    name varchar(50) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS api_http_header(
    id int NOT NULL COMMENT '',
    name varchar(250) NOT NULL COMMENT '',
    value varchar(250) NULL DEFAULT '' COMMENT '',
    scope_id int NOT NULL DEFAULT '1' COMMENT '',
    priority smallint NOT NULL DEFAULT '1' COMMENT 'Use only the highest priority header',
    enabled smallint NOT NULL DEFAULT '1' COMMENT '',
    solution_id int NOT NULL DEFAULT'1',
    created_on datetime NOT NULL DEFAULT current_timestamp COMMENT '',
    FOREIGN KEY(solution_id) REFERENCES api_solution(id),
    FOREIGN KEY(scope_id) REFERENCES api_http_header_scope(id),
    PRIMARY KEY(id),
    UNIQUE KEY(name, scope_id, priority)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


/* MCP Server */
-- Vorschlag: Metadaten für MCP-Tools (nicht im Repo eingespielt)
-- Danach Metadaten-Cache neu bauen (tools/metadata.py + post_metacache.sql).

CREATE TABLE IF NOT EXISTS api_mcp_tool (
    id int NOT NULL AUTO_INCREMENT COMMENT 'Unique ID',
    name varchar(64) NOT NULL COMMENT 'Toolname für MCP, z. B. iot_offline_devices',
    description varchar(1000) NOT NULL COMMENT 'Beschreibung für das Modell - wann und wofür das Tool genutzt wird',
    action varchar(250) NOT NULL COMMENT 'Action-Name = api_event_handler.publisher (event=execute)',
    input_schema text NULL COMMENT 'JSON-Schema der Argumente',
    is_read_only smallint NOT NULL DEFAULT '-1' COMMENT '-1: liest nur 0: schreibt',
    is_enabled smallint NOT NULL DEFAULT '-1' COMMENT '-1: enabled 0=disabled',
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY(solution_id) REFERENCES api_solution(id),
    PRIMARY KEY(id),
    UNIQUE KEY(name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
-- docs/mcp-output-schema.md: JSON Schema of the output of the action (outputSchema, structuredContent)
ALTER TABLE api_mcp_tool ADD COLUMN IF NOT EXISTS output_schema text NULL COMMENT 'JSON-Schema des Ergebnisses (output der Aktion)' AFTER input_schema;
-- docs/ai-agent.md, 4.3: tool is loaded for every agent automatically (write tools only with allow_write)
ALTER TABLE api_mcp_tool ADD COLUMN IF NOT EXISTS is_agent_default smallint NOT NULL DEFAULT '0' COMMENT '-1: für Agenten automatisch laden 0: nur über api_ai_agent_tool' AFTER is_read_only;
/* End MCP Server */

/* AI agents (docs/ai-agent.md, 4.8) */
-- async runs (thread or queue) log in as the caller of the action instead of system (4.8.3)
ALTER TABLE api_event_handler ADD COLUMN IF NOT EXISTS run_as_caller smallint NOT NULL DEFAULT '0' COMMENT '-1: async runs log in as the caller (api_process_log.user_id) instead of system' AFTER run_queue;
-- short name from solution.json, set by tools/solution.py, folder ai/<solution_key>/ (4.5.2)
ALTER TABLE api_solution ADD COLUMN IF NOT EXISTS solution_key varchar(50) NULL COMMENT 'short name from solution.json, folder ai/<solution_key>/';

CREATE TABLE IF NOT EXISTS api_ai_agent(
    id int NOT NULL AUTO_INCREMENT,
    name varchar(100) NOT NULL COMMENT 'unique name, input agent of api_ai_agent_execute',
    description varchar(1000) NULL COMMENT 'what the agent is for',
    prompt text NOT NULL COMMENT 'the task in natural language',
    context text NULL COMMENT 'further context files with prefix db: or fs:, one per line or a json list',
    max_steps int NOT NULL DEFAULT '10' COMMENT 'most rounds with the model',
    allow_write smallint NOT NULL DEFAULT '0' COMMENT '-1: also the automatic write tools (is_agent_default)',
    is_action smallint NOT NULL DEFAULT '-1' COMMENT '-1: can be started with the action api_ai_agent_execute',
    owner_id int NULL COMMENT 'the agent runs with the rights of this user',
    is_enabled smallint NOT NULL DEFAULT '-1',
    solution_id int NOT NULL DEFAULT '1',
    PRIMARY KEY(id),
    UNIQUE KEY(name),
    FOREIGN KEY(owner_id) REFERENCES api_user(id),
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_ai_agent AUTO_INCREMENT=900000000;
-- result of the latest run, kept until the next run (api_process_log is cleaned up)
ALTER TABLE api_ai_agent
    ADD COLUMN IF NOT EXISTS last_status varchar(20) NULL COMMENT 'done or error of the latest run' AFTER is_enabled,
    ADD COLUMN IF NOT EXISTS last_answer longtext NULL COMMENT 'answer of the latest run, error text if it failed' AFTER last_status,
    ADD COLUMN IF NOT EXISTS last_answer_on datetime NULL COMMENT 'end of the latest run (local time)' AFTER last_answer,
    ADD COLUMN IF NOT EXISTS last_process_id varchar(250) NULL COMMENT 'api_process_log.id of the latest run' AFTER last_answer_on;

-- additional tools of an agent, independent of allow_write (4.3)
CREATE TABLE IF NOT EXISTS api_ai_agent_tool(
    id int NOT NULL AUTO_INCREMENT,
    agent_id int NOT NULL,
    tool_id int NOT NULL,
    solution_id int NOT NULL DEFAULT '1',
    PRIMARY KEY(id),
    UNIQUE KEY(agent_id, tool_id),
    FOREIGN KEY(agent_id) REFERENCES api_ai_agent(id) ON DELETE CASCADE,
    FOREIGN KEY(tool_id) REFERENCES api_mcp_tool(id) ON DELETE CASCADE,
    FOREIGN KEY(solution_id) REFERENCES api_solution(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
ALTER TABLE api_ai_agent_tool AUTO_INCREMENT=900000000;
/* End AI agents */

/* Module store (docs/module-store.md) */
CREATE TABLE IF NOT EXISTS api_solution_store_status (
    id varchar(20) NOT NULL,
    name varchar(100) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE IF NOT EXISTS api_solution_store (
    id int NOT NULL COMMENT 'solution_id of the module from solution.json, no reference to api_solution',
    name varchar(50) NOT NULL COMMENT 'name of the module',
    description text NULL,
    repo_url varchar(250) NOT NULL COMMENT 'repository on GitHub',
    ref varchar(100) NOT NULL COMMENT 'branch or tag',
    sub_path varchar(250) NULL COMMENT 'folder of the module, empty for the root folder',
    latest_commit varchar(40) NULL COMMENT 'latest commit of ref at the last check',
    checked_on datetime NULL COMMENT 'time of the last check',
    status_id varchar(20) NOT NULL DEFAULT 'AVAILABLE',
    status_info text NULL COMMENT 'message of the last check or installation',
    is_enabled smallint NOT NULL DEFAULT '-1' COMMENT '-1: followed by update/upgrade 0: not followed',
    solution_id int NOT NULL DEFAULT '1',
    FOREIGN KEY(solution_id) REFERENCES api_solution(id),
    FOREIGN KEY(status_id) REFERENCES api_solution_store_status(id),
    PRIMARY KEY(id),
    UNIQUE KEY(name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
/* End module store */

/* Notifications (docs/notification.md): queue api_notification, sent per channel by its plugin */
CREATE TABLE IF NOT EXISTS api_notification_status(
    id varchar(20) NOT NULL,
    name varchar(100) NOT NULL,
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO api_notification_status(id, name) VALUES ('new', 'Neu');
INSERT IGNORE INTO api_notification_status(id, name) VALUES ('sent', 'Gesendet');
INSERT IGNORE INTO api_notification_status(id, name) VALUES ('failed', 'Fehlgeschlagen');

CREATE TABLE IF NOT EXISTS api_notification_channel(
    id varchar(50) NOT NULL,
    name varchar(100) NOT NULL,
    description varchar(1000) NULL COMMENT 'what the channel does (for people and AI)',
    PRIMARY KEY(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT IGNORE INTO api_notification_channel(id, name, description)
    VALUES ('nc_talk', 'Nextcloud Talk', 'Versand als Chatnachricht in einen Nextcloud-Talk-Raum (Plugin api_notification_nc_talk, Zugang in api_setting notification.nc_talk.*).');

CREATE TABLE IF NOT EXISTS api_notification(
    id int NOT NULL AUTO_INCREMENT,
    message varchar(1000) NOT NULL,
    channel_id varchar(50) NOT NULL DEFAULT 'nc_talk' COMMENT 'way of sending, references api_notification_channel',
    status_id varchar(20) NOT NULL DEFAULT 'new',
    attempts int NOT NULL DEFAULT '0',
    last_error varchar(250) NULL,
    sent_on timestamp NULL,
    created_on timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    PRIMARY KEY(id),
    KEY(channel_id, status_id),
    CONSTRAINT api_notification_channel FOREIGN KEY(channel_id) REFERENCES api_notification_channel(id),
    CONSTRAINT api_notification_status FOREIGN KEY(status_id) REFERENCES api_notification_status(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
/* End notifications */

call api_proc_prepare_api_tables();
