\c postgres
DROP DATABASE IF EXISTS cipapp;
CREATE DATABASE cipapp;
\c cipapp

CREATE TABLE "user" (
    user_id         SERIAL PRIMARY KEY,
    fname           VARCHAR(50) NOT NULL,
    lname           VARCHAR(50) NOT NULL,
    email           VARCHAR(150) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    date_of_birth   DATE         NOT NULL
);

CREATE TABLE department (
    dep_id    SERIAL PRIMARY KEY,
    dep_name  VARCHAR(50) NOT NULL,
    dep_email VARCHAR(150) NOT NULL
);

CREATE TABLE student (
    user_id       INT PRIMARY KEY,
    university_id VARCHAR(20)  NOT NULL UNIQUE,
    major         VARCHAR(100) NOT NULL,
    year_status   VARCHAR(30)  NOT NULL,
    CONSTRAINT fk_student_is_a_user FOREIGN KEY (user_id) REFERENCES "user"(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE aui_staff (
    user_id         INT PRIMARY KEY,
    aui_employee_id VARCHAR(20)  NOT NULL UNIQUE,
    job_title       VARCHAR(100) NOT NULL,
    start_date      DATE         NOT NULL,
    dep_id          INT          NOT NULL,
    CONSTRAINT fk_aui_staff_is_a_user       FOREIGN KEY (user_id) REFERENCES "user"(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_aui_staff_belongs_to_dep  FOREIGN KEY (dep_id)  REFERENCES department(dep_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);


CREATE TABLE skills (
    skill_id   SERIAL PRIMARY KEY,
    skill_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE student_skill (
    user_id  INT NOT NULL,
    skill_id INT NOT NULL,
    level    VARCHAR(30),
    PRIMARY KEY (user_id, skill_id),
    CONSTRAINT of_a_student FOREIGN KEY (user_id)  REFERENCES student(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT has_skill   FOREIGN KEY (skill_id) REFERENCES skills(skill_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);


CREATE TABLE category (
    category_id   SERIAL PRIMARY KEY,
    category_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE contact_person (
    contact_id    SERIAL PRIMARY KEY,
    contact_name  VARCHAR(100) NOT NULL,
    contact_title VARCHAR(100) NOT NULL,
    contact_phone VARCHAR(30)  NOT NULL,
    contact_email VARCHAR(150) NOT NULL UNIQUE
);

CREATE TABLE institution (
    institution_id        SERIAL PRIMARY KEY,
    description           TEXT         NOT NULL,
    name                  VARCHAR(100) NOT NULL,
    category_id           INT          NOT NULL,
    contact_id            INT          NOT NULL,
    address               VARCHAR(255) NOT NULL,
    accepts_volunteers    BOOLEAN      NOT NULL DEFAULT TRUE,
    verified_by           INT NULL,            -- aui_staff.user_id
    verification_status   VARCHAR(30) NULL,
    verification_date     DATE NULL,
    CONSTRAINT institution_belongs_to_category FOREIGN KEY (category_id) REFERENCES category(category_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT has_contact FOREIGN KEY (contact_id) REFERENCES contact_person(contact_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT verifies FOREIGN KEY (verified_by) REFERENCES aui_staff(user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
);

CREATE TABLE institution_staff (
    user_id        INT PRIMARY KEY,
    job_title      VARCHAR(100) NOT NULL,
    start_date     DATE         NOT NULL,
    is_supervisor  BOOLEAN      NOT NULL DEFAULT FALSE,
    staff_code     VARCHAR(30)  NOT NULL UNIQUE,
    institution_id INT          NOT NULL,
    CONSTRAINT fk_institution_staff_is_a_user  FOREIGN KEY (user_id) REFERENCES "user"(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT works_at FOREIGN KEY (institution_id) REFERENCES institution(institution_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);


CREATE TABLE opportunity (
    institution_id INT          NOT NULL,
    opp_num        INT          NOT NULL,
    title          VARCHAR(100) NOT NULL,
    description    TEXT         NOT NULL,
    location       VARCHAR(200) NOT NULL,
    mode           VARCHAR(30)  NOT NULL,
    capacity       INT          NOT NULL CHECK (capacity > 0),
    semester       VARCHAR(30)  NOT NULL,
    PRIMARY KEY (institution_id, opp_num),
    CONSTRAINT offers FOREIGN KEY (institution_id) REFERENCES institution(institution_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE opportunity_skill (
    institution_id INT NOT NULL,
    opp_num        INT NOT NULL,
    skill_id       INT NOT NULL,
    is_mandatory   BOOLEAN,
    PRIMARY KEY (institution_id, opp_num, skill_id),
    CONSTRAINT requiring_opportunity FOREIGN KEY (institution_id, opp_num)
        REFERENCES opportunity(institution_id, opp_num)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT skill_for_opportunity FOREIGN KEY (skill_id) REFERENCES skills(skill_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE certification (
    certif_id       SERIAL PRIMARY KEY,
    certif_status   VARCHAR(30) NOT NULL,
    decision_date   DATE        NOT NULL,
    valid_until     DATE        NOT NULL,
    approved_by     INT         NOT NULL,         -- aui_staff.user_id
    opp_num         INT         NOT NULL,
    institution_id  INT         NOT NULL,
    CONSTRAINT approves  FOREIGN KEY (approved_by) REFERENCES aui_staff(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT certifies FOREIGN KEY (institution_id, opp_num)
        REFERENCES opportunity(institution_id, opp_num)
        ON UPDATE CASCADE ON DELETE CASCADE
);


CREATE TABLE application (
    application_id  SERIAL PRIMARY KEY,
    applicant_id    INT         NOT NULL,   -- student.user_id
    status          VARCHAR(30) NOT NULL,
    decided_by      INT NULL,               -- institution_staff.user_id
    decided_at      TIMESTAMP NULL,
    decision        VARCHAR(30) NULL,
    opp_num         INT NOT NULL,
    institution_id  INT NOT NULL,
    CONSTRAINT has_an FOREIGN KEY (applicant_id) REFERENCES student(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT accepts    FOREIGN KEY (decided_by) REFERENCES institution_staff(user_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT applies_for FOREIGN KEY (institution_id, opp_num)
        REFERENCES opportunity(institution_id, opp_num)
        ON UPDATE CASCADE ON DELETE RESTRICT
);


CREATE TABLE timesheet (
    timesheet_id   SERIAL PRIMARY KEY,
    total_hours    DECIMAL(5,2) NOT NULL DEFAULT 0 CHECK (total_hours >= 0),
    status         VARCHAR(30)  NOT NULL,
    signed_by      INT NULL,                        -- institution_staff.user_id
    application_id INT NOT NULL UNIQUE,             -- 1:1 with application
    signed_at      TIMESTAMP NULL,
    approved_at    TIMESTAMP NULL,
    CONSTRAINT signs_and_approves FOREIGN KEY (signed_by)      REFERENCES institution_staff(user_id)
        ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT generates FOREIGN KEY (application_id) REFERENCES application(application_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE timesheet_entry (
    date       DATE NOT NULL,
    timesheet_id INT  NOT NULL,
    start_time   TIME NOT NULL,
    end_time     TIME NOT NULL,
    PRIMARY KEY (timesheet_id, date),
    CONSTRAINT contains FOREIGN KEY (timesheet_id) REFERENCES timesheet(timesheet_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT chk_time CHECK (end_time > start_time)
);

CREATE TABLE evaluation (
    eval_id                      SERIAL PRIMARY KEY,
    eval_report                  TEXT         NOT NULL,
    worked_hours                 DECIMAL(5,2) NOT NULL,
    overall_satisfaction         VARCHAR(30)  NOT NULL,
    written_by                   INT NOT NULL,        -- institution_staff.user_id
    application_id               INT NOT NULL UNIQUE, -- 1:1 with application
    validated_by                 INT NULL,            -- aui_staff.user_id
    validation_date              DATE NULL,
    validation_status            VARCHAR(30) NULL,
    CONSTRAINT writes    FOREIGN KEY (written_by)      REFERENCES institution_staff(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT evaluates FOREIGN KEY (application_id)  REFERENCES application(application_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT validates FOREIGN KEY (validated_by)    REFERENCES aui_staff(user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
);


CREATE TABLE course_access_grant (
    grant_id     SERIAL PRIMARY KEY,
    grant_status VARCHAR(30) NOT NULL,
    requested_at TIMESTAMP   NOT NULL,
    granted_at   TIMESTAMP NULL,
    grantee_id   INT NOT NULL,                      -- student.user_id
    requested_by INT NOT NULL,                      -- aui_staff.user_id (CIP)
    processed_by INT NULL,                          -- aui_staff.user_id (registrar)
    CONSTRAINT is_granted FOREIGN KEY (grantee_id)   REFERENCES student(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT requests FOREIGN KEY (requested_by) REFERENCES aui_staff(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT processes  FOREIGN KEY (processed_by) REFERENCES aui_staff(user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
);


CREATE TABLE task (
    task_id              SERIAL PRIMARY KEY,
    task_title           VARCHAR(100) NOT NULL,
    task_description     TEXT         NOT NULL,
    task_type            VARCHAR(30)  NOT NULL,     -- face to face / online
    task_estimated_hours DECIMAL(4,2) NOT NULL,
    task_location        VARCHAR(200) NULL,
    task_deadline        TIMESTAMP NULL,
    opp_num              INT NOT NULL,
    institution_id       INT NOT NULL,
    created_by           INT NOT NULL,              -- institution_staff.user_id
    CONSTRAINT includes FOREIGN KEY (institution_id, opp_num)
        REFERENCES opportunity(institution_id, opp_num)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT creates  FOREIGN KEY (created_by) REFERENCES institution_staff(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE task_assignment (
    assignee_id    INT NOT NULL,                    -- student.user_id
    task_id        INT NOT NULL,
    scheduled_date DATE NOT NULL,
    start_time     TIME NOT NULL,
    end_time       TIME NOT NULL,
    status         VARCHAR(30) NOT NULL,
    PRIMARY KEY (assignee_id, task_id),
    CONSTRAINT assigned_to_do FOREIGN KEY (assignee_id) REFERENCES student(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT is_assigned    FOREIGN KEY (task_id)    REFERENCES task(task_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE issue_report (
    issue_id                SERIAL PRIMARY KEY,
    issue_title             VARCHAR(100) NOT NULL,
    issue_description       TEXT         NOT NULL,
    severity                VARCHAR(30)  NOT NULL,
    issue_status            VARCHAR(30)  NOT NULL,
    issue_report_created_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    issue_attachment_url    VARCHAR(500) NULL,
    reported_by             INT NOT NULL,           -- student.user_id
    task_id                 INT NOT NULL,
    CONSTRAINT reports  FOREIGN KEY (reported_by) REFERENCES student(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT concerns FOREIGN KEY (task_id)     REFERENCES task(task_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE issue_reply (
    reply_number     INT NOT NULL,
    issue_id         INT NOT NULL,
    reply_message    TEXT NOT NULL,
    reply_created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    replied_by       INT NOT NULL,                  -- institution_staff.user_id
    PRIMARY KEY (issue_id, reply_number),
    CONSTRAINT has_reply    FOREIGN KEY (issue_id)   REFERENCES issue_report(issue_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT writes_reply FOREIGN KEY (replied_by) REFERENCES institution_staff(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE supervising (
    supervisor_id  INT  NOT NULL,                   -- institution_staff.user_id
    supervisee_id  INT  NOT NULL,                   -- student.user_id
    start_date DATE NOT NULL,
    PRIMARY KEY (supervisor_id, supervisee_id),
    CONSTRAINT supervises  FOREIGN KEY (supervisor_id) REFERENCES institution_staff(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT supervised  FOREIGN KEY (supervisee_id) REFERENCES student(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);


CREATE TABLE conversation (
    conv_id         SERIAL PRIMARY KEY,
    conv_type       VARCHAR(40) NOT NULL,
    conv_created_at TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE conv_participation (
    user_id   INT NOT NULL,
    conv_id   INT NOT NULL,
    joined_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, conv_id),
    CONSTRAINT is_part_of FOREIGN KEY (user_id) REFERENCES "user"(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT has  FOREIGN KEY (conv_id) REFERENCES conversation(conv_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE message (
    msg_id      SERIAL PRIMARY KEY,
    msg_body    TEXT      NOT NULL,
    msg_read_at TIMESTAMP NULL,
    msg_sent_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    conv_id     INT NOT NULL,
    user_id     INT NOT NULL,
    CONSTRAINT contains_message FOREIGN KEY (conv_id) REFERENCES conversation(conv_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT sends FOREIGN KEY (user_id) REFERENCES "user"(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE TABLE notification (
    notif_id         SERIAL PRIMARY KEY,
    notif_content    TEXT      NOT NULL,
    notif_is_read    BOOLEAN   NOT NULL DEFAULT FALSE,
    notif_created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user_id          INT NOT NULL,
    CONSTRAINT receives FOREIGN KEY (user_id) REFERENCES "user"(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE TABLE audit_log (
    log_id      SERIAL PRIMARY KEY,
    action      VARCHAR(50) NOT NULL,
    entity_type VARCHAR(50) NOT NULL,
    old_value   TEXT NULL,
    new_value   TEXT NULL,
    logged_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user_id     INT NOT NULL,
    CONSTRAINT performs FOREIGN KEY (user_id) REFERENCES "user"(user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
);



-- ======================================================================
-- SAMPLE DATA
-- ======================================================================



-- Departments
INSERT INTO department (dep_id, dep_name, dep_email) VALUES
  (1, 'Community Involvement Program (CIP)', 'cip@aui.ma'),
  (2, 'Office of the Registrar', 'registrar@aui.ma'),
  (3, 'School of Humanities and Social Sciences', 'shss@aui.ma'),
  (4, 'Office of Student Life', 'studentlife@aui.ma'),
  (5, 'School of Science and Engineering', 'sse@aui.ma'),
  (6, 'School of Business Administration', 'sba@aui.ma');

-- Users (1-8 AUI staff, 9-28 students, 29-40 institution staff)
INSERT INTO "user" (user_id, fname, lname, email, hashed_password, date_of_birth) VALUES
  (1, 'Samira', 'Benkirane', 's.benkirane@aui.ma', '$2b$12$NmLaz82c.IMiK3/8mYweqruHpJji4QlBts50Jx9M08wfz7BaOEL06', '1976-04-12'),
  (2, 'Youssef', 'Alaoui', 'y.alaoui@aui.ma', '$2b$12$Q7bN46exl7x1Xjg/CR48sXf8591Cjm4K2f3V07Gg9tKWyQ3/J.3IX', '1984-09-03'),
  (3, 'Imane', 'Tazi', 'i.tazi@aui.ma', '$2b$12$dNDgrR.m8Pa6OjIzSPlyvRXu/LvHEqrBB6nk3nN95TRY1p4bGxCXU', '1989-01-22'),
  (4, 'Rachid', 'El Fassi', 'r.elfassi@aui.ma', '$2b$12$DE3W7AOZPSVvg0zIvlVqUf59zi5Un72NhKZb.J4oyVBrSrZMhZjgO', '1979-06-30'),
  (5, 'Nadia', 'Berrada', 'n.berrada@aui.ma', '$2b$12$KfK1TLFrVLmhGjmSfeG/yez/FKcAlNKqm4CxmZ50NtevjrF1BiojN', '1986-11-15'),
  (6, 'Karim', 'Bennani', 'k.bennani@aui.ma', '$2b$12$kzmApXFMSNNCOrkB0OrzvuczaOVBweQbAAh7zfmPJUCfpmF/d6FaR', '1973-02-08'),
  (7, 'Latifa', 'Ouazzani', 'l.ouazzani@aui.ma', '$2b$12$xsbhpXtr446lWSyR8.ryCUIktfPKAZlDwuSLIQvoflDWSjjirPvW/', '1981-07-19'),
  (8, 'Omar', 'Chraibi', 'o.chraibi@aui.ma', '$2b$12$70rTBUmQSBM.tGtkZRdOLn8LHufkNq69Ndr4qIGJ9lfaTn1on9xmU', '1992-12-05'),
  (9, 'Amine', 'Lahlou', 'a.lahlou@aui.ma', '$2b$12$X5aqqyuZR2O1goNmg2fQgboQNgj4xxAoypK9Y0roFxU/geOoz67p/', '2003-11-14'),
  (10, 'Salma', 'Ghazouani', 's.ghazouani@aui.ma', '$2b$12$CaNgnAY4htIW/KRoa5YTlIzPLBgzDVb6ppqm7e8neC8PA7se5Xthx', '2004-02-27'),
  (11, 'Yassine', 'Mekouar', 'y.mekouar@aui.ma', '$2b$12$kZEyGk7Jn8mpsVHUevLZB5cY0OZg8PnswWRRQOFChkUPgrO4TVEVR', '2004-06-09'),
  (12, 'Khadija', 'Ait Ouhmad', 'k.aitouhmad@aui.ma', '$2b$12$y8BkasJ5yRnQD6.FKreoBSWJ01XTca9ZtS004sYl27JZXMIrSMUY1', '2004-08-21'),
  (13, 'Mehdi', 'Zniber', 'm.zniber@aui.ma', '$2b$12$W0BQgisw/74gr8PLQar4uEneI55qKhjCIDG3Lv47ARmPBLwJTeADH', '2005-01-17'),
  (14, 'Oumaima', 'Rahhali', 'o.rahhali@aui.ma', '$2b$12$NoRl6cn5dxcmzD8dV2WM6u7A9ZvC5Pjcmg1BrTNtZHT4xMLzx.dXE', '2005-04-03'),
  (15, 'Anas', 'Bouzidi', 'a.bouzidi@aui.ma', '$2b$12$fTgtIeTCZM3Cr5CW7EjJTGhY.iD6fHTc9Erbw5JdC/yvJ2UTcTXpx', '2005-05-30'),
  (16, 'Hiba', 'Skalli', 'h.skalli@aui.ma', '$2b$12$hT5JAqHOd6RnU9MP.uJ9zprIAecMudkUl/BpU4Kd6S7MGO.lQyeA2', '2005-09-12'),
  (17, 'Zakaria', 'El Amrani', 'z.elamrani@aui.ma', '$2b$12$jRu.2NKbn2Gvh22ke3y6jmTLBYZjxanTKbvOowYkufq3dUkCXkT1O', '2005-10-25'),
  (18, 'Meryem', 'Chafiq', 'm.chafiq@aui.ma', '$2b$12$2u9FlCpkyaiqqva/z0vsdurBLcZU8w6S1WtBIKMZwN4qKzcnl.KGp', '2006-02-08'),
  (19, 'Ismail', 'Tahiri', 'i.tahiri@aui.ma', '$2b$12$R4yKLW8pVNJqcR25K0OJA50G29F36qKEyV0Ged0LqT/Qlf1LasHyI', '2006-03-19'),
  (20, 'Ghita', 'Benjelloun', 'g.benjelloun@aui.ma', '$2b$12$fm0lbVzeCe4jyfY2SrlflMd.XpmNpx05uLt13nur/rvqe7/sy5DAj', '2006-07-02'),
  (21, 'Adam', 'Fassi Fihri', 'a.fassifihri@aui.ma', '$2b$12$EMo1fvke.YZFHbUEs4LEjOLzbMGLHvCP2Biyt2WEzlRgTwEG4y72Q', '2006-01-11'),
  (22, 'Lina', 'Kettani', 'l.kettani@aui.ma', '$2b$12$.iKO1Wg5RYnSjBLW5vHswH/sJhaWpeJkMHa5qPTRWeNve6sWWUs6G', '2005-12-06'),
  (23, 'Soufiane', 'Naciri', 's.naciri@aui.ma', '$2b$12$PiEqah6ClRg4wLYlNfzH7mikOEGj1JXX/BmXBmKe9yoaDr980FpsX', '2004-10-29'),
  (24, 'Rania', 'Slaoui', 'r.slaoui@aui.ma', '$2b$12$eqxIA15ED6Q6xNrNfNd0aYhZ4/NC6qUwOXkUl1i011XJwutZ8fmco', '2006-05-16'),
  (25, 'Bilal', 'Hajji', 'b.hajji@aui.ma', '$2b$12$JWgVI4Uaaly54DhjJDh5pGv1mzJNhNFOdnmafg/iTh7h4HOggw/Uw', '2006-08-23'),
  (26, 'Yasmine', 'Alami', 'y.alami@aui.ma', '$2b$12$Jtx..GFADmOAA8EAL2EXR9XaCt3CXCl73KzxHLlxcrII.VBdcCEl.', '2005-03-08'),
  (27, 'Othmane', 'Guessous', 'o.guessous@aui.ma', '$2b$12$Y..lTvX2J19KpqUdDIPz2DJR36Ap9UTYGWX8FO8KzNtNPLj8Ax6pm', '2004-12-01'),
  (28, 'Aya', 'Mansouri', 'a.mansouri@aui.ma', '$2b$12$fmF0wboKw9zQm5XeJPgN4SufaywRTBU/PlRRBjPxSa5BsDuFN3/kN', '2006-09-30'),
  (29, 'Fatima Zahra', 'Bouchta', 'f.bouchta@ifrane-environnement.ma', '$2b$12$mN5ELbbQpUvs1W6P5wCPKxLUKWqxF4DATOZxwoYfaO8jwmnCGXsNE', '1982-05-18'),
  (30, 'Abdelilah', 'Mernissi', 'a.mernissi@ifrane-environnement.ma', '$2b$12$E1W8H6HNTgacsHzpsCyALneZLvHDWBQUq.SLrS.tNIgPeMZiMAPZx', '1990-10-02'),
  (31, 'Soumaya', 'El Khattabi', 's.elkhattabi@dar-al-hanane.ma', '$2b$12$GbtOMOVUZuY858wDj/slTivniReP31gHS8le2xxDh5JabwEspAiws', '1985-03-27'),
  (32, 'Mustapha', 'Lamrani', 'm.lamrani@csc-ifrane.ma', '$2b$12$4/yEp0fabY5Tv75L/xieixlDd4UBmzdOzv.7pvurIykF9UDd1TVC2', '1978-12-11'),
  (33, 'Hassan', 'Ouchen', 'h.ouchen@ecole-almassira.ma', '$2b$12$yod9JM.B9yABUOT/9AJ0QflV9QEuRhgZG52g0vgYTYM1623SIiJtZ', '1971-08-09'),
  (34, 'Wafae', 'Sebti', 'w.sebti@ecole-almassira.ma', '$2b$12$jk2w2PqUGCYZTHO1wzST5JaWNUg8JtBOtRVF8jTpvn9W6K8xZjnR1', '1988-06-14'),
  (35, 'Brahim', 'Ait Lahcen', 'b.aitlahcen@fondation-cedre.ma', '$2b$12$C0fm.HHjtiyC1sioDB4gnMiM.MYcGt0DfBX5HozG/HFMpifluGsLr', '1980-04-21'),
  (36, 'Naima', 'El Kadiri', 'n.elkadiri@dar-sakina.ma', '$2b$12$8qdPGETqjCTGFiodHkUa8bZu2mKzniQg5kf/ogDutsr1PnVgn1HzZ', '1975-11-30'),
  (37, 'Zineb', 'Boutaleb', 'z.boutaleb@coop-timahdite.ma', '$2b$12$fBqxIZt9sAyiSzvNlYdH5IgaB8h432vWxH/lgH1GbeD0m0bLgWshx', '1983-09-05'),
  (38, 'Reda', 'Filali', 'r.filali@fes-digital-hub.ma', '$2b$12$MF3qu2M9QhvxjHTQ/VgpOoASt52G8u9exN84qm8py0/tsjWy8F9pW', '1991-02-16'),
  (39, 'Salaheddine', 'Moutawakil', 's.moutawakil@sport-adapte-ifrane.ma', '$2b$12$GwVfk4G83fXyhDXP/HJ2TPEYn4pCmD685pkr6JBMvUZWP3J7hmNhZ', '1987-07-24'),
  (40, 'Malika', 'Hamdaoui', 'm.hamdaoui@banque-alimentaire-fm.ma', '$2b$12$mNNnY93Wxx7l7Hl5XPaJTgtP87MaU3ge/jaDzhUSlYNkZXpJYKjo6', '1979-03-13');

-- AUI staff
INSERT INTO aui_staff (user_id, aui_employee_id, job_title, start_date, dep_id) VALUES
  (1, 'AUI-E-1007', 'CIP Director', '2012-08-20', 1),
  (2, 'AUI-E-1132', 'CIP Coordinator', '2015-09-01', 1),
  (3, 'AUI-E-1248', 'CIP Program Officer', '2019-01-14', 1),
  (4, 'AUI-E-0986', 'Senior Registrar Officer', '2010-02-01', 2),
  (5, 'AUI-E-1190', 'Assistant Registrar', '2017-06-12', 2),
  (6, 'AUI-E-0874', 'Dean of Student Life', '2008-09-01', 4),
  (7, 'AUI-E-1103', 'Faculty Advisor, SHSS', '2014-09-01', 3),
  (8, 'AUI-E-1315', 'CIP Administrative Assistant', '2022-02-07', 1);

-- Students
INSERT INTO student (user_id, university_id, major, year_status) VALUES
  (9, '230112', 'Computer Science', 'Senior'),
  (10, '230287', 'Communication Studies', 'Senior'),
  (11, '230341', 'Engineering and Management Science', 'Senior'),
  (12, '230455', 'International Studies', 'Senior'),
  (13, '240198', 'Business Administration', 'Junior'),
  (14, '240263', 'Human Resource Development', 'Junior'),
  (15, '240377', 'Biotechnology', 'Junior'),
  (16, '240422', 'Business Administration', 'Junior'),
  (17, '240519', 'General Engineering', 'Junior'),
  (18, '250134', 'Communication Studies', 'Sophomore'),
  (19, '250208', 'Computer Science', 'Sophomore'),
  (20, '250316', 'Biotechnology', 'Sophomore'),
  (21, '250427', 'International Studies', 'Sophomore'),
  (22, '240588', 'Business Administration', 'Junior'),
  (23, '230603', 'Engineering and Management Science', 'Senior'),
  (24, '250571', 'Human Resource Development', 'Sophomore'),
  (25, '250644', 'Computer Science', 'Sophomore'),
  (26, '240701', 'Communication Studies', 'Junior'),
  (27, '230729', 'Business Administration', 'Senior'),
  (28, '250812', 'Biotechnology', 'Sophomore');

-- Skills
INSERT INTO skills (skill_id, skill_name) VALUES
  (1, 'Arabic'),
  (2, 'French'),
  (3, 'English'),
  (4, 'Tamazight'),
  (5, 'Tutoring and Teaching'),
  (6, 'First Aid'),
  (7, 'Computer Literacy'),
  (8, 'Graphic Design'),
  (9, 'Social Media Management'),
  (10, 'Data Entry'),
  (11, 'Event Organization'),
  (12, 'Public Speaking'),
  (13, 'Photography'),
  (14, 'Sports Coaching'),
  (15, 'Environmental Awareness'),
  (16, 'Basic Accounting'),
  (17, 'Web Development'),
  (18, 'Active Listening and Counseling'),
  (19, 'Translation'),
  (20, 'Fundraising');

-- Student skills
INSERT INTO student_skill (user_id, skill_id, level) VALUES
  (9, 7, 'Advanced'),
  (9, 17, 'Advanced'),
  (9, 2, 'Advanced'),
  (9, 3, 'Advanced'),
  (9, 5, 'Intermediate'),
  (9, 1, 'Native'),
  (10, 5, 'Advanced'),
  (10, 2, 'Advanced'),
  (10, 1, 'Native'),
  (10, 3, 'Advanced'),
  (10, 12, 'Intermediate'),
  (11, 15, 'Intermediate'),
  (11, 6, 'Intermediate'),
  (11, 1, 'Native'),
  (11, 2, 'Intermediate'),
  (12, 3, 'Advanced'),
  (12, 12, 'Advanced'),
  (12, 5, 'Intermediate'),
  (12, 19, 'Intermediate'),
  (12, 1, 'Native'),
  (13, 11, 'Advanced'),
  (13, 1, 'Native'),
  (13, 2, 'Advanced'),
  (13, 20, 'Intermediate'),
  (13, 16, 'Beginner'),
  (14, 1, 'Native'),
  (14, 18, 'Advanced'),
  (14, 4, 'Native'),
  (14, 2, 'Intermediate'),
  (15, 6, 'Advanced'),
  (15, 1, 'Native'),
  (15, 2, 'Advanced'),
  (15, 18, 'Intermediate'),
  (16, 9, 'Advanced'),
  (16, 13, 'Advanced'),
  (16, 8, 'Intermediate'),
  (16, 2, 'Advanced'),
  (17, 12, 'Advanced'),
  (17, 15, 'Advanced'),
  (17, 2, 'Intermediate'),
  (17, 4, 'Native'),
  (18, 11, 'Intermediate'),
  (18, 8, 'Advanced'),
  (18, 18, 'Intermediate'),
  (18, 1, 'Native'),
  (19, 5, 'Advanced'),
  (19, 1, 'Native'),
  (19, 2, 'Advanced'),
  (19, 7, 'Advanced'),
  (20, 15, 'Advanced'),
  (20, 13, 'Intermediate'),
  (20, 10, 'Advanced'),
  (20, 3, 'Advanced'),
  (21, 14, 'Advanced'),
  (21, 6, 'Advanced'),
  (21, 3, 'Advanced'),
  (21, 1, 'Native'),
  (22, 10, 'Advanced'),
  (22, 16, 'Intermediate'),
  (22, 1, 'Native'),
  (22, 2, 'Advanced'),
  (23, 10, 'Intermediate'),
  (23, 16, 'Advanced'),
  (23, 1, 'Native'),
  (23, 14, 'Intermediate'),
  (24, 5, 'Intermediate'),
  (24, 1, 'Native'),
  (24, 2, 'Advanced'),
  (25, 17, 'Advanced'),
  (25, 7, 'Advanced'),
  (25, 3, 'Advanced'),
  (26, 3, 'Advanced'),
  (26, 9, 'Intermediate'),
  (26, 13, 'Beginner'),
  (27, 16, 'Advanced'),
  (27, 20, 'Intermediate'),
  (27, 3, 'Advanced'),
  (28, 6, 'Intermediate'),
  (28, 15, 'Intermediate'),
  (28, 1, 'Native');

-- Institution categories
INSERT INTO category (category_id, category_name) VALUES
  (1, 'Education'),
  (2, 'Health and Wellness'),
  (3, 'Environment and Conservation'),
  (4, 'Social Services'),
  (5, 'Elderly Care'),
  (6, 'Disability Support'),
  (7, 'Women''s Empowerment and Local Economy'),
  (8, 'Technology and Digital Literacy');

-- Contact persons of the institutions (one row per person)
INSERT INTO contact_person (contact_id, contact_name, contact_title, contact_phone, contact_email) VALUES
  (1, 'Fatima Zahra Bouchta', 'Program Director', '+212 535 56 21 40', 'contact@ifrane-environnement.ma'),
  (2, 'Soumaya El Khattabi', 'Social Worker', '+212 535 56 33 18', 'contact@dar-al-hanane.ma'),
  (3, 'Dr. Mustapha Lamrani', 'Volunteer Services Coordinator', '+212 535 56 62 05', 'benevolat@csc-ifrane.ma'),
  (4, 'Hassan Ouchen', 'School Principal', '+212 535 56 71 22', 'direction@ecole-almassira.ma'),
  (5, 'Brahim Ait Lahcen', 'Conservation Officer', '+212 535 56 40 77', 'info@fondation-cedre.ma'),
  (6, 'Naima El Kadiri', 'Center Manager', '+212 535 52 18 90', 'contact@dar-sakina.ma'),
  (7, 'Zineb Boutaleb', 'Cooperative President', '+212 661 23 45 67', 'coop.timahdite@gmail.com'),
  (8, 'Reda Filali', 'Training Manager', '+212 535 62 40 11', 'hello@fes-digital-hub.ma'),
  (9, 'Salaheddine Moutawakil', 'Head Coach', '+212 535 56 28 63', 'contact@sport-adapte-ifrane.ma'),
  (10, 'Malika Hamdaoui', 'Logistics Manager', '+212 535 64 90 30', 'logistique@banque-alimentaire-fm.ma'),
  (11, 'Aicha Oubella', 'President', '+212 662 10 98 76', 'tilila.azrou@gmail.com');

-- Partner institutions
INSERT INTO institution (institution_id, description, name, category_id, contact_id, address, accepts_volunteers, verified_by, verification_status, verification_date) VALUES
  (1, 'Local environmental association founded in 2009 that protects the cedar and oak forests of the Middle Atlas through reforestation, trail maintenance and school awareness campaigns.', 'Association Ifrane Environnement', 3, 1, 'Avenue Hassan II, Ifrane 53000', TRUE, 2, 'Verified', '2023-10-12'),
  (2, 'Residential and day-care center for orphaned and vulnerable children in Azrou, offering schooling support, meals and recreational activities.', 'Association Dar Al Hanane', 4, 2, 'Quartier Administratif, Azrou 53100', TRUE, 3, 'Verified', '2023-11-03'),
  (3, 'Public community health center providing primary care, maternal health and vaccination services to the Ifrane population.', 'Centre de Sante Communautaire d''Ifrane', 2, 3, 'Rue Mohammed V, Ifrane 53000', FALSE, 2, 'Verified', '2024-01-18'),
  (4, 'Public primary school serving about 420 pupils in Ifrane, with a strong focus on language learning and remedial support.', 'Ecole Primaire Al Massira', 1, 4, 'Avenue de la Marche Verte, Ifrane 53000', TRUE, 3, 'Verified', '2023-09-25'),
  (5, 'Foundation dedicated to the conservation of the Atlas cedar forest, running biodiversity monitoring and ecotourism education programs.', 'Fondation du Cedre de l''Atlas', 3, 5, 'Route du Cedre Gouraud, Azrou 53100', TRUE, 2, 'Verified', '2024-02-09'),
  (6, 'Nursing home hosting 45 elderly residents in Meknes, offering social activities, companionship and health follow-up.', 'Dar Sakina - Maison de Retraite', 5, 6, 'Hay Riad, Meknes 50000', TRUE, 3, 'Verified', '2023-12-05'),
  (7, 'Women''s weaving cooperative of 28 members producing traditional Middle Atlas carpets and blankets.', 'Cooperative Feminine de Tissage de Timahdite', 7, 7, 'Centre de Timahdite, Province d''Ifrane 53250', TRUE, 2, 'Verified', '2024-03-14'),
  (8, 'Non-profit training center offering free digital skills classes to youth and job seekers in Fes.', 'Fes Digital Hub', 8, 8, 'Avenue Allal Ben Abdellah, Fes 30000', TRUE, 3, 'Verified', '2024-04-22'),
  (9, 'Association promoting adapted sports and inclusion for children and young adults with physical and intellectual disabilities.', 'Association Sport Adapte Ifrane', 6, 9, 'Complexe Sportif Municipal, Ifrane 53000', TRUE, 2, 'Verified', '2025-01-30'),
  (10, 'Regional food bank collecting and redistributing food to more than 1,200 families across Fes-Meknes.', 'Banque Alimentaire Fes-Meknes', 4, 10, 'Zone Industrielle Sidi Brahim, Fes 30000', TRUE, 3, 'Verified', '2023-10-30'),
  (11, 'Cultural association promoting Amazigh language and heritage through after-school classes in Azrou.', 'Association Tilila Amazighe', 1, 11, 'Hay Al Qods, Azrou 53100', TRUE, NULL, 'Pending', NULL);

-- Institution staff
INSERT INTO institution_staff (user_id, job_title, start_date, is_supervisor, staff_code, institution_id) VALUES
  (29, 'Program Director', '2016-03-01', TRUE, 'IS-0001', 1),
  (30, 'Field Coordinator', '2020-09-14', FALSE, 'IS-0002', 1),
  (31, 'Social Worker', '2014-01-06', TRUE, 'IS-0003', 2),
  (32, 'Volunteer Services Coordinator', '2012-06-01', TRUE, 'IS-0004', 3),
  (33, 'School Principal', '2009-09-01', TRUE, 'IS-0005', 4),
  (34, 'English Teacher', '2018-09-03', FALSE, 'IS-0006', 4),
  (35, 'Conservation Officer', '2013-05-20', TRUE, 'IS-0007', 5),
  (36, 'Center Manager', '2011-02-01', TRUE, 'IS-0008', 6),
  (37, 'Cooperative President', '2015-07-01', TRUE, 'IS-0009', 7),
  (38, 'Training Manager', '2019-10-07', TRUE, 'IS-0010', 8),
  (39, 'Head Coach', '2017-01-09', TRUE, 'IS-0011', 9),
  (40, 'Logistics Manager', '2010-11-15', TRUE, 'IS-0012', 10);

-- Opportunities
INSERT INTO opportunity (institution_id, opp_num, title, description, location, mode, capacity, semester) VALUES
  (1, 1, 'Cedar Reforestation and Trail Maintenance', 'Plant cedar and oak seedlings, water young trees and clear and re-mark hiking trails in the Michlifen area under the supervision of forestry technicians.', 'Michlifen Forest, Ifrane', 'On-site', 12, 'Spring 2026'),
  (1, 2, 'Environmental Awareness in Local Schools', 'Prepare and deliver interactive sessions on recycling, water conservation and forest protection to primary school classes in Ifrane.', 'Primary schools of Ifrane', 'On-site', 6, 'Fall 2026'),
  (2, 1, 'After-School Tutoring for Children', 'Help children aged 6 to 14 with homework in Arabic, French and mathematics, and prepare simple reading and revision material.', 'Dar Al Hanane, Azrou', 'On-site', 6, 'Spring 2026'),
  (2, 2, 'Weekend Arts and Recreation Workshops', 'Organize painting, crafts and group games on Saturdays to support the emotional well-being of the children hosted at the center.', 'Dar Al Hanane, Azrou', 'On-site', 5, 'Fall 2026'),
  (3, 1, 'Patient Reception and Orientation Support', 'Welcome patients, guide them to the right service, help with queue management and assist elderly patients with forms.', 'Centre de Sante Communautaire, Ifrane', 'On-site', 3, 'Spring 2026'),
  (4, 1, 'English Conversation Club for Pupils', 'Run weekly English conversation sessions with 5th and 6th grade pupils using games, songs and storytelling.', 'Ecole Primaire Al Massira, Ifrane', 'On-site', 4, 'Spring 2026'),
  (4, 2, 'Primary Math Support Groups', 'Lead small remedial groups for pupils who struggle with basic arithmetic, working alongside the class teachers.', 'Ecole Primaire Al Massira, Ifrane', 'On-site', 3, 'Fall 2026'),
  (5, 1, 'Cedar Forest Biodiversity Monitoring', 'Take part in bird, plant and tracks surveys in the Azrou cedar forest and record observations in the foundation''s monitoring database.', 'Cedar forest, Azrou', 'On-site', 4, 'Fall 2026'),
  (6, 1, 'Elderly Companionship and Activities', 'Spend time with residents, organize board games, reading hours and storytelling afternoons, and accompany walks in the garden.', 'Dar Sakina, Meknes', 'On-site', 4, 'Spring 2026'),
  (7, 1, 'Digital Marketing for a Women''s Weaving Cooperative', 'Create the cooperative''s social media presence, photograph products and train members to publish and answer customer messages.', 'Timahdite and remote', 'Hybrid', 2, 'Spring 2026'),
  (8, 1, 'Digital Literacy Workshops for Youth', 'Co-facilitate weekly workshops on office tools, email and CV writing for teenagers and job seekers.', 'Fes Digital Hub, Fes', 'Hybrid', 5, 'Spring 2026'),
  (8, 2, 'Websites for Local NGOs', 'Design and publish simple websites for small associations in the region.', 'Remote', 'Online', 3, 'Fall 2026'),
  (9, 1, 'Adapted Sports Sessions Assistant', 'Assist coaches during weekly sports sessions for children and young adults with disabilities, helping with drills, safety and group motivation.', 'Complexe Sportif Municipal, Ifrane', 'On-site', 4, 'Fall 2026'),
  (10, 1, 'Food Warehouse Logistics Support', 'Help with inventory counts, sorting donations and planning weekly delivery routes to partner associations.', 'Banque Alimentaire, Fes', 'On-site', 4, 'Fall 2026'),
  (10, 2, 'Ramadan Food Basket Campaign', 'Sort, pack and distribute Ramadan food baskets to families in Fes and Azrou during the campaign period.', 'Fes and Azrou', 'On-site', 10, 'Spring 2026');

-- Skills required by opportunities
INSERT INTO opportunity_skill (institution_id, opp_num, skill_id, is_mandatory) VALUES
  (1, 1, 15, TRUE),
  (1, 1, 6, FALSE),
  (1, 2, 12, TRUE),
  (1, 2, 15, TRUE),
  (1, 2, 2, FALSE),
  (1, 2, 4, FALSE),
  (2, 1, 5, TRUE),
  (2, 1, 2, TRUE),
  (2, 1, 1, FALSE),
  (2, 2, 11, FALSE),
  (2, 2, 8, FALSE),
  (2, 2, 18, FALSE),
  (3, 1, 6, TRUE),
  (3, 1, 1, TRUE),
  (3, 1, 2, TRUE),
  (3, 1, 18, FALSE),
  (4, 1, 3, TRUE),
  (4, 1, 12, FALSE),
  (4, 1, 5, FALSE),
  (4, 2, 5, TRUE),
  (4, 2, 1, FALSE),
  (4, 2, 2, FALSE),
  (5, 1, 15, TRUE),
  (5, 1, 13, FALSE),
  (5, 1, 10, FALSE),
  (6, 1, 1, TRUE),
  (6, 1, 18, TRUE),
  (6, 1, 4, FALSE),
  (7, 1, 9, TRUE),
  (7, 1, 13, TRUE),
  (7, 1, 8, FALSE),
  (7, 1, 2, FALSE),
  (8, 1, 7, TRUE),
  (8, 1, 2, TRUE),
  (8, 1, 5, FALSE),
  (8, 2, 17, TRUE),
  (8, 2, 8, FALSE),
  (8, 2, 3, FALSE),
  (9, 1, 14, TRUE),
  (9, 1, 6, FALSE),
  (10, 1, 10, TRUE),
  (10, 1, 16, FALSE),
  (10, 1, 1, FALSE),
  (10, 2, 11, TRUE),
  (10, 2, 1, TRUE),
  (10, 2, 20, FALSE);

-- CIP certifications of opportunities
INSERT INTO certification (certif_id, certif_status, decision_date, valid_until, approved_by, opp_num, institution_id) VALUES
  (1, 'Approved', '2025-12-10', '2026-06-30', 2, 1, 1),
  (2, 'Approved', '2025-12-10', '2026-06-30', 2, 1, 2),
  (3, 'Approved', '2025-12-12', '2026-06-30', 3, 1, 3),
  (4, 'Approved', '2025-12-12', '2026-06-30', 3, 1, 4),
  (5, 'Approved', '2025-12-15', '2026-06-30', 2, 1, 6),
  (6, 'Approved', '2025-12-15', '2026-06-30', 2, 1, 7),
  (7, 'Approved', '2025-12-18', '2026-06-30', 3, 1, 8),
  (8, 'Approved', '2026-01-20', '2026-06-30', 2, 2, 10),
  (9, 'Approved', '2026-07-08', '2027-01-31', 2, 2, 1),
  (10, 'Approved', '2026-07-08', '2027-01-31', 2, 2, 2),
  (11, 'Approved', '2026-07-10', '2027-01-31', 3, 2, 4),
  (12, 'Approved', '2026-07-10', '2027-01-31', 3, 1, 5),
  (13, 'Approved', '2026-07-15', '2027-01-31', 2, 1, 9),
  (14, 'Approved', '2026-07-15', '2027-01-31', 3, 1, 10),
  (15, 'Rejected', '2026-07-20', '2026-07-20', 2, 2, 8);

-- Applications
INSERT INTO application (application_id, applicant_id, status, decided_by, decided_at, decision, opp_num, institution_id) VALUES
  (1, 9, 'Completed', 38, '2026-01-27 10:15:00', 'Accepted', 1, 8),
  (2, 10, 'Completed', 31, '2026-01-28 14:40:00', 'Accepted', 1, 2),
  (3, 11, 'Completed', 29, '2026-01-29 09:05:00', 'Accepted', 1, 1),
  (4, 12, 'Completed', 33, '2026-01-22 11:30:00', 'Accepted', 1, 4),
  (5, 13, 'Completed', 40, '2026-02-09 16:20:00', 'Accepted', 2, 10),
  (6, 14, 'Completed', 36, '2026-01-30 13:00:00', 'Accepted', 1, 6),
  (7, 15, 'Completed', 32, '2026-02-04 10:45:00', 'Accepted', 1, 3),
  (8, 16, 'Completed', 37, '2026-02-05 15:10:00', 'Accepted', 1, 7),
  (9, 17, 'Accepted', 29, '2026-09-24 10:00:00', 'Accepted', 2, 1),
  (10, 18, 'Accepted', 31, '2026-09-25 11:20:00', 'Accepted', 2, 2),
  (11, 19, 'Accepted', 33, '2026-09-22 09:40:00', 'Accepted', 2, 4),
  (12, 20, 'Accepted', 35, '2026-10-02 14:15:00', 'Accepted', 1, 5),
  (13, 21, 'Accepted', 39, '2026-09-28 16:00:00', 'Accepted', 1, 9),
  (14, 22, 'Accepted', 40, '2026-09-29 10:30:00', 'Accepted', 1, 10),
  (15, 23, 'Accepted', 40, '2026-09-29 10:45:00', 'Accepted', 1, 10),
  (16, 24, 'Accepted', 34, '2026-09-30 15:25:00', 'Accepted', 2, 4),
  (17, 25, 'Pending', NULL, NULL, NULL, 1, 5),
  (18, 26, 'Pending', NULL, NULL, NULL, 1, 9),
  (19, 27, 'Rejected', 29, '2026-09-26 12:00:00', 'Rejected', 2, 1),
  (20, 28, 'Withdrawn', NULL, NULL, NULL, 2, 2),
  (21, 26, 'Rejected', 32, '2026-02-03 09:50:00', 'Rejected', 1, 3);
  
-- Timesheets (total_hours = sum of entries)
INSERT INTO timesheet (timesheet_id, total_hours, status, signed_by, application_id, signed_at, approved_at) VALUES
  (1, 30.0, 'Approved', 38, 1, '2026-04-08 11:00:00', '2026-04-11 09:30:00'),
  (2, 30.0, 'Approved', 31, 2, '2026-04-23 11:00:00', '2026-04-26 09:30:00'),
  (3, 36.0, 'Approved', 29, 3, '2026-04-05 11:00:00', '2026-04-08 09:30:00'),
  (4, 30.0, 'Approved', 33, 4, '2026-05-05 11:00:00', '2026-05-08 09:30:00'),
  (5, 32.0, 'Approved', 40, 5, '2026-03-16 11:00:00', '2026-03-19 09:30:00'),
  (6, 33.0, 'Approved', 36, 6, '2026-04-24 11:00:00', '2026-04-27 09:30:00'),
  (7, 35.0, 'Approved', 32, 7, '2026-04-16 11:00:00', '2026-04-19 09:30:00'),
  (8, 33.0, 'Approved', 37, 8, '2026-04-21 11:00:00', '2026-04-24 09:30:00'),
  (9, 14.0, 'Draft', NULL, 9, NULL, NULL),
  (10, 21.0, 'Submitted', NULL, 10, NULL, NULL),
  (11, 16.0, 'Signed', 33, 11, '2026-11-18 16:10:00', NULL),
  (12, 24.0, 'Draft', NULL, 12, NULL, NULL),
  (13, 20.0, 'Submitted', NULL, 13, NULL, NULL),
  (14, 28.0, 'Draft', NULL, 14, NULL, NULL),
  (15, 18.0, 'Draft', NULL, 15, NULL, NULL),
  (16, 12.0, 'Submitted', NULL, 16, NULL, NULL);

-- Timesheet entries
INSERT INTO timesheet_entry (date, timesheet_id, start_time, end_time) VALUES
  ('2026-02-03', 1, '14:00:00', '17:00:00'),
  ('2026-02-10', 1, '14:00:00', '17:00:00'),
  ('2026-02-17', 1, '14:00:00', '17:00:00'),
  ('2026-02-24', 1, '14:00:00', '17:00:00'),
  ('2026-03-03', 1, '14:00:00', '17:00:00'),
  ('2026-03-10', 1, '14:00:00', '17:00:00'),
  ('2026-03-17', 1, '14:00:00', '17:00:00'),
  ('2026-03-24', 1, '14:00:00', '17:00:00'),
  ('2026-03-31', 1, '14:00:00', '17:00:00'),
  ('2026-04-07', 1, '14:00:00', '17:00:00'),
  ('2026-02-04', 2, '16:00:00', '18:30:00'),
  ('2026-02-11', 2, '16:00:00', '18:30:00'),
  ('2026-02-18', 2, '16:00:00', '18:30:00'),
  ('2026-02-25', 2, '16:00:00', '18:30:00'),
  ('2026-03-04', 2, '16:00:00', '18:30:00'),
  ('2026-03-11', 2, '16:00:00', '18:30:00'),
  ('2026-03-18', 2, '16:00:00', '18:30:00'),
  ('2026-03-25', 2, '16:00:00', '18:30:00'),
  ('2026-04-01', 2, '16:00:00', '18:30:00'),
  ('2026-04-08', 2, '16:00:00', '18:30:00'),
  ('2026-04-15', 2, '16:00:00', '18:30:00'),
  ('2026-04-22', 2, '16:00:00', '18:30:00'),
  ('2026-02-07', 3, '09:00:00', '13:00:00'),
  ('2026-02-14', 3, '09:00:00', '13:00:00'),
  ('2026-02-21', 3, '09:00:00', '13:00:00'),
  ('2026-02-28', 3, '09:00:00', '13:00:00'),
  ('2026-03-07', 3, '09:00:00', '13:00:00'),
  ('2026-03-14', 3, '09:00:00', '13:00:00'),
  ('2026-03-21', 3, '09:00:00', '13:00:00'),
  ('2026-03-28', 3, '09:00:00', '13:00:00'),
  ('2026-04-04', 3, '09:00:00', '13:00:00'),
  ('2026-01-26', 4, '13:30:00', '15:30:00'),
  ('2026-02-02', 4, '13:30:00', '15:30:00'),
  ('2026-02-09', 4, '13:30:00', '15:30:00'),
  ('2026-02-16', 4, '13:30:00', '15:30:00'),
  ('2026-02-23', 4, '13:30:00', '15:30:00'),
  ('2026-03-02', 4, '13:30:00', '15:30:00'),
  ('2026-03-09', 4, '13:30:00', '15:30:00'),
  ('2026-03-16', 4, '13:30:00', '15:30:00'),
  ('2026-03-23', 4, '13:30:00', '15:30:00'),
  ('2026-03-30', 4, '13:30:00', '15:30:00'),
  ('2026-04-06', 4, '13:30:00', '15:30:00'),
  ('2026-04-13', 4, '13:30:00', '15:30:00'),
  ('2026-04-20', 4, '13:30:00', '15:30:00'),
  ('2026-04-27', 4, '13:30:00', '15:30:00'),
  ('2026-05-04', 4, '13:30:00', '15:30:00'),
  ('2026-02-21', 5, '10:00:00', '14:00:00'),
  ('2026-02-22', 5, '10:00:00', '14:00:00'),
  ('2026-02-28', 5, '10:00:00', '14:00:00'),
  ('2026-03-01', 5, '10:00:00', '14:00:00'),
  ('2026-03-07', 5, '10:00:00', '14:00:00'),
  ('2026-03-08', 5, '10:00:00', '14:00:00'),
  ('2026-03-14', 5, '10:00:00', '14:00:00'),
  ('2026-03-15', 5, '10:00:00', '14:00:00'),
  ('2026-02-05', 6, '15:00:00', '18:00:00'),
  ('2026-02-12', 6, '15:00:00', '18:00:00'),
  ('2026-02-19', 6, '15:00:00', '18:00:00'),
  ('2026-02-26', 6, '15:00:00', '18:00:00'),
  ('2026-03-05', 6, '15:00:00', '18:00:00'),
  ('2026-03-12', 6, '15:00:00', '18:00:00'),
  ('2026-03-26', 6, '15:00:00', '18:00:00'),
  ('2026-04-02', 6, '15:00:00', '18:00:00'),
  ('2026-04-09', 6, '15:00:00', '18:00:00'),
  ('2026-04-16', 6, '15:00:00', '18:00:00'),
  ('2026-04-23', 6, '15:00:00', '18:00:00'),
  ('2026-02-11', 7, '09:00:00', '12:30:00'),
  ('2026-02-18', 7, '09:00:00', '12:30:00'),
  ('2026-02-25', 7, '09:00:00', '12:30:00'),
  ('2026-03-04', 7, '09:00:00', '12:30:00'),
  ('2026-03-11', 7, '09:00:00', '12:30:00'),
  ('2026-03-18', 7, '09:00:00', '12:30:00'),
  ('2026-03-25', 7, '09:00:00', '12:30:00'),
  ('2026-04-01', 7, '09:00:00', '12:30:00'),
  ('2026-04-08', 7, '09:00:00', '12:30:00'),
  ('2026-04-15', 7, '09:00:00', '12:30:00'),
  ('2026-02-09', 8, '17:00:00', '20:00:00'),
  ('2026-02-16', 8, '17:00:00', '20:00:00'),
  ('2026-02-23', 8, '17:00:00', '20:00:00'),
  ('2026-03-02', 8, '17:00:00', '20:00:00'),
  ('2026-03-09', 8, '17:00:00', '20:00:00'),
  ('2026-03-16', 8, '17:00:00', '20:00:00'),
  ('2026-03-23', 8, '17:00:00', '20:00:00'),
  ('2026-03-30', 8, '17:00:00', '20:00:00'),
  ('2026-04-06', 8, '17:00:00', '20:00:00'),
  ('2026-04-13', 8, '17:00:00', '20:00:00'),
  ('2026-04-20', 8, '17:00:00', '20:00:00'),
  ('2026-10-07', 9, '14:00:00', '16:00:00'),
  ('2026-10-14', 9, '14:00:00', '16:00:00'),
  ('2026-10-21', 9, '14:00:00', '16:00:00'),
  ('2026-10-28', 9, '14:00:00', '16:00:00'),
  ('2026-11-04', 9, '14:00:00', '16:00:00'),
  ('2026-11-11', 9, '14:00:00', '16:00:00'),
  ('2026-11-18', 9, '14:00:00', '16:00:00'),
  ('2026-10-03', 10, '10:00:00', '13:00:00'),
  ('2026-10-10', 10, '10:00:00', '13:00:00'),
  ('2026-10-17', 10, '10:00:00', '13:00:00'),
  ('2026-10-24', 10, '10:00:00', '13:00:00'),
  ('2026-10-31', 10, '10:00:00', '13:00:00'),
  ('2026-11-07', 10, '10:00:00', '13:00:00'),
  ('2026-11-14', 10, '10:00:00', '13:00:00'),
  ('2026-09-29', 11, '13:30:00', '15:30:00'),
  ('2026-10-06', 11, '13:30:00', '15:30:00'),
  ('2026-10-13', 11, '13:30:00', '15:30:00'),
  ('2026-10-20', 11, '13:30:00', '15:30:00'),
  ('2026-10-27', 11, '13:30:00', '15:30:00'),
  ('2026-11-03', 11, '13:30:00', '15:30:00'),
  ('2026-11-10', 11, '13:30:00', '15:30:00'),
  ('2026-11-17', 11, '13:30:00', '15:30:00'),
  ('2026-10-10', 12, '08:30:00', '12:30:00'),
  ('2026-10-17', 12, '08:30:00', '12:30:00'),
  ('2026-10-24', 12, '08:30:00', '12:30:00'),
  ('2026-10-31', 12, '08:30:00', '12:30:00'),
  ('2026-11-07', 12, '08:30:00', '12:30:00'),
  ('2026-11-14', 12, '08:30:00', '12:30:00'),
  ('2026-10-01', 13, '15:00:00', '17:30:00'),
  ('2026-10-08', 13, '15:00:00', '17:30:00'),
  ('2026-10-15', 13, '15:00:00', '17:30:00'),
  ('2026-10-22', 13, '15:00:00', '17:30:00'),
  ('2026-10-29', 13, '15:00:00', '17:30:00'),
  ('2026-11-05', 13, '15:00:00', '17:30:00'),
  ('2026-11-12', 13, '15:00:00', '17:30:00'),
  ('2026-11-19', 13, '15:00:00', '17:30:00'),
  ('2026-10-04', 14, '09:00:00', '13:00:00'),
  ('2026-10-11', 14, '09:00:00', '13:00:00'),
  ('2026-10-18', 14, '09:00:00', '13:00:00'),
  ('2026-10-25', 14, '09:00:00', '13:00:00'),
  ('2026-11-01', 14, '09:00:00', '13:00:00'),
  ('2026-11-08', 14, '09:00:00', '13:00:00'),
  ('2026-11-15', 14, '09:00:00', '13:00:00'),
  ('2026-10-11', 15, '09:00:00', '12:00:00'),
  ('2026-10-18', 15, '09:00:00', '12:00:00'),
  ('2026-10-25', 15, '09:00:00', '12:00:00'),
  ('2026-11-01', 15, '09:00:00', '12:00:00'),
  ('2026-11-08', 15, '09:00:00', '12:00:00'),
  ('2026-11-15', 15, '09:00:00', '12:00:00'),
  ('2026-10-13', 16, '13:30:00', '15:30:00'),
  ('2026-10-20', 16, '13:30:00', '15:30:00'),
  ('2026-10-27', 16, '13:30:00', '15:30:00'),
  ('2026-11-03', 16, '13:30:00', '15:30:00'),
  ('2026-11-10', 16, '13:30:00', '15:30:00'),
  ('2026-11-17', 16, '13:30:00', '15:30:00');

-- Evaluations of Spring 2026 placements
INSERT INTO evaluation (eval_id, eval_report, worked_hours, overall_satisfaction, written_by, application_id, validated_by, validation_date, validation_status) VALUES
  (1, 'Amine delivered the Excel and Word modules with patience and technical confidence. Participants aged 15 to 19 stayed engaged and several wrote their first CV on a computer thanks to his help. He was punctual and reliable throughout the semester.', 30.0, 'Excellent', 38, 1, 2, '2026-05-11', 'Validated'),
  (2, 'Salma supported about twelve children with homework in French and Arabic and created worksheets that our team now reuses. She built a warm relationship with the children and respected our child-protection rules at all times.', 30.0, 'Excellent', 31, 2, 2, '2026-05-11', 'Validated'),
  (3, 'Yassine took part in all Saturday planting and trail sessions in Michlifen and showed strong team spirit. He took the initiative to organize the seedling inventory and helped guide newer volunteers.', 36.0, 'Very Good', 29, 3, 3, '2026-05-12', 'Validated'),
  (4, 'Khadija led the English conversation club with creativity, using songs and role plays. Pupils gained confidence speaking and the class teachers noticed clear progress in participation.', 30.0, 'Excellent', 33, 4, 3, '2026-05-12', 'Validated'),
  (5, 'Mehdi coordinated packing teams during the Ramadan campaign and helped distribute baskets to more than 250 families in Fes and Azrou. He remained organized and calm under pressure during peak days.', 32.0, 'Very Good', 40, 5, 2, '2026-05-13', 'Validated'),
  (6, 'Oumaima earned the residents'' trust through daily conversation and organized a Tamazight storytelling afternoon that the residents still mention. She showed empathy and professionalism.', 33.0, 'Excellent', 36, 6, 3, '2026-05-13', 'Validated'),
  (7, 'Anas welcomed patients at the reception desk, guided them in Arabic and French and handled queues calmly. He only needs to strengthen his habits regarding patient confidentiality.', 35.0, 'Good', 32, 7, 2, '2026-05-14', 'Validated'),
  (8, 'Hiba created the cooperative''s Instagram page, photographed forty products and trained two members to publish posts independently. Communication with the cooperative was always respectful and clear.', 33.0, 'Very Good', 37, 8, NULL, NULL, 'Pending');

-- Course access grants (CIP request -> Registrar)
INSERT INTO course_access_grant (grant_id, grant_status, requested_at, granted_at, grantee_id, requested_by, processed_by) VALUES
  (1, 'Granted', '2026-05-12 10:00:00', '2026-05-15 14:30:00', 9, 2, 4),
  (2, 'Granted', '2026-05-12 10:05:00', '2026-05-15 14:35:00', 10, 2, 4),
  (3, 'Granted', '2026-05-13 09:15:00', '2026-05-18 09:20:00', 11, 3, 5),
  (4, 'Granted', '2026-05-13 09:20:00', '2026-05-18 09:25:00', 12, 3, 5),
  (5, 'Granted', '2026-05-14 11:00:00', '2026-05-19 10:10:00', 13, 2, 4),
  (6, 'Granted', '2026-05-14 11:05:00', '2026-05-19 10:15:00', 14, 3, 4),
  (7, 'Granted', '2026-05-15 09:30:00', '2026-05-20 11:00:00', 15, 2, 5);

-- Tasks
INSERT INTO task (task_id, task_title, task_description, task_type, task_estimated_hours, task_location, task_deadline, opp_num, institution_id, created_by) VALUES
  (1, 'Prepare Excel basics lesson slides', 'Prepare a 20-slide presentation and practice exercises on spreadsheets for beginners.', 'Online', 4.0, 'Online (Microsoft Teams)', '2026-02-10 18:00:00', 1, 8, 38),
  (2, 'Co-facilitate weekly digital literacy workshop', 'Assist the trainer, answer participants'' questions and check that exercises are completed.', 'Face to face', 3.0, 'Fes Digital Hub, Fes', NULL, 1, 8, 38),
  (3, 'Homework help sessions', 'Sit with small groups of children and help them complete their daily homework.', 'Face to face', 2.5, 'Dar Al Hanane, Azrou', NULL, 1, 2, 31),
  (4, 'Prepare French reading worksheets', 'Create graded French reading worksheets for children in grades 2 to 4.', 'Online', 3.0, 'Online', '2026-02-18 18:00:00', 1, 2, 31),
  (5, 'Plant cedar and oak seedlings', 'Plant and water seedlings in the marked reforestation plots.', 'Face to face', 4.0, 'Michlifen Forest, Ifrane', '2026-03-14 13:00:00', 1, 1, 29),
  (6, 'Clear and re-mark hiking trail', 'Remove fallen branches and repaint trail markers along the lake trail.', 'Face to face', 4.0, 'Aguelmame Sidi Ali trail, Azrou', '2026-03-28 13:00:00', 1, 1, 30),
  (7, 'Lead English conversation group', 'Prepare and lead a 45-minute conversation activity for a group of 12 pupils.', 'Face to face', 2.0, 'Ecole Primaire Al Massira, Ifrane', NULL, 1, 4, 33),
  (8, 'Sort and pack Ramadan food baskets', 'Check expiry dates and pack standard baskets following the checklist.', 'Face to face', 4.0, 'Warehouse, Zone Industrielle Sidi Brahim, Fes', '2026-03-08 14:00:00', 2, 10, 40),
  (9, 'Assist basket distribution in Azrou', 'Accompany the delivery van and hand over baskets to registered families.', 'Face to face', 4.0, 'Azrou', '2026-03-15 14:00:00', 2, 10, 40),
  (10, 'Board games and reading hour', 'Organize a weekly afternoon of board games and reading aloud with the residents.', 'Face to face', 3.0, 'Dar Sakina, Meknes', NULL, 1, 6, 36),
  (11, 'Reception desk orientation shifts', 'Welcome patients and direct them to consultation rooms.', 'Face to face', 3.5, 'Centre de Sante Communautaire, Ifrane', NULL, 1, 3, 32),
  (12, 'Create Instagram page and product photo catalog', 'Open the cooperative''s Instagram account and publish a first catalog of 40 products.', 'Online', 3.0, 'Online', '2026-03-30 18:00:00', 1, 7, 37),
  (13, 'Deliver recycling session in Grade 4 classes', 'Present the sorting-waste game to two Grade 4 classes.', 'Face to face', 2.0, 'Primary schools, Ifrane', '2026-11-30 12:00:00', 2, 1, 29),
  (14, 'Run weekend painting and craft workshop', 'Lead a painting workshop on the theme of autumn in the Atlas.', 'Face to face', 3.0, 'Dar Al Hanane, Azrou', '2026-12-05 13:00:00', 2, 2, 31),
  (15, 'Math remediation small groups', 'Lead a group of 5 pupils through addition and subtraction exercises.', 'Face to face', 2.0, 'Ecole Primaire Al Massira, Ifrane', NULL, 2, 4, 34),
  (16, 'Bird and plant species field survey', 'Walk the survey transect and record species seen.', 'Face to face', 4.0, 'Cedar forest, Azrou', '2026-12-12 13:00:00', 1, 5, 35),
  (17, 'Assist adapted football drills', 'Support the coach during warm-ups and passing drills.', 'Face to face', 2.5, 'Complexe Sportif Municipal, Ifrane', NULL, 1, 9, 39),
  (18, 'Warehouse inventory count', 'Count and record stock by category using the inventory sheet.', 'Face to face', 4.0, 'Warehouse, Zone Industrielle Sidi Brahim, Fes', '2026-11-30 17:00:00', 1, 10, 40),
  (19, 'Plan weekly delivery routes', 'Update the route plan for partner associations using the shared spreadsheet.', 'Online', 3.0, 'Online', '2026-12-03 18:00:00', 1, 10, 40),
  (20, 'Log field observations in monitoring database', 'Enter survey results into the foundation''s database.', 'Online', 2.0, 'Online', '2026-12-15 18:00:00', 1, 5, 35),
  (21, 'Draft website content for partner NGOs', 'Write the About and Contact pages for three partner associations.', 'Online', 3.0, 'Online', '2026-12-20 18:00:00', 2, 8, 38);

-- Task assignments
INSERT INTO task_assignment (assignee_id, task_id, scheduled_date, start_time, end_time, status) VALUES
  (9, 1, '2026-02-05', '09:00', '13:00', 'Completed'),
  (9, 2, '2026-02-03', '14:00', '17:00', 'Completed'),
  (10, 3, '2026-02-04', '16:00', '18:30', 'Completed'),
  (10, 4, '2026-02-11', '10:00', '13:00', 'Completed'),
  (11, 5, '2026-02-07', '09:00', '13:00', 'Completed'),
  (11, 6, '2026-02-14', '09:00', '13:00', 'Completed'),
  (12, 7, '2026-01-26', '13:30', '15:30', 'Completed'),
  (13, 8, '2026-02-21', '10:00', '14:00', 'Completed'),
  (13, 9, '2026-02-22', '10:00', '14:00', 'Completed'),
  (14, 10, '2026-02-05', '15:00', '18:00', 'Completed'),
  (15, 11, '2026-02-11', '09:00', '12:30', 'Completed'),
  (16, 12, '2026-02-09', '17:00', '20:00', 'Completed'),
  (17, 13, '2026-11-18', '14:00', '16:00', 'Completed'),
  (18, 14, '2026-11-14', '10:00', '13:00', 'Completed'),
  (19, 15, '2026-11-17', '13:30', '15:30', 'Completed'),
  (20, 16, '2026-11-14', '08:30', '12:30', 'Completed'),
  (20, 20, '2026-11-25', '16:00', '18:00', 'Scheduled'),
  (21, 17, '2026-11-19', '15:00', '17:30', 'Completed'),
  (22, 18, '2026-11-22', '09:00', '13:00', 'In Progress'),
  (23, 18, '2026-11-22', '09:00', '12:00', 'In Progress'),
  (23, 19, '2026-11-26', '18:00', '21:00', 'Scheduled'),
  (24, 15, '2026-11-24', '13:30', '15:30', 'Scheduled');

-- Issue reports
INSERT INTO issue_report (issue_id, issue_title, issue_description, severity, issue_status, issue_report_created_at, issue_attachment_url, reported_by, task_id) VALUES
  (1, 'Not enough planting tools', 'Only four shovels were available for twelve volunteers, which slowed down the planting session.', 'Medium', 'Resolved', '2026-02-07 13:20:00', NULL, 11, 5),
  (2, 'Delay in transport to Azrou distribution point', 'The van arrived 45 minutes late, so the distribution only started after noon.', 'High', 'Resolved', '2026-02-22 14:30:00', 'https://cipapp.aui.ma/uploads/issues/2026/issue_2_van_schedule.pdf', 13, 9),
  (3, 'Classroom unavailable for math group', 'The usual room was used for a school meeting, so the group had to work in the corridor.', 'Low', 'Resolved', '2026-10-20 15:45:00', NULL, 19, 15),
  (4, 'Uneven surface on the training field', 'Several holes on the pitch make some drills unsafe for participants with balance difficulties.', 'High', 'In Progress', '2026-11-05 17:10:00', 'https://cipapp.aui.ma/uploads/issues/2026/issue_4_field_photo.jpg', 21, 17),
  (5, 'Cannot open the shared inventory spreadsheet', 'The shared sheet asks for permission and I cannot open it with my AUI account.', 'Low', 'Open', '2026-11-22 09:35:00', NULL, 22, 18),
  (6, 'Exam week conflict with conversation club', 'My midterm schedule overlaps with the Monday session. Can the session be moved to Thursday?', 'Medium', 'Resolved', '2026-03-09 18:05:00', NULL, 12, 7),
  (7, 'Muddy trail during survey', 'After the rain the trail was very muddy and slippery. I would need waterproof boots or a different date.', 'Medium', 'In Progress', '2026-11-15 10:20:00', NULL, 20, 16);

-- Issue replies
INSERT INTO issue_reply (reply_number, issue_id, reply_message, reply_created_at, replied_by) VALUES
  (1, 1, 'Thank you for flagging this. We will bring six more shovels and gloves next Saturday.', '2026-02-08 09:10:00', 30),
  (2, 1, 'The additional tools are now stored at the forestry post. We consider this resolved.', '2026-02-12 18:00:00', 29),
  (1, 2, 'We apologize for the delay. The van schedule has been revised and the driver will now pick up volunteers at 8:30.', '2026-02-23 10:00:00', 40),
  (1, 3, 'The room is now reserved every Tuesday. Sorry for the inconvenience.', '2026-10-21 08:30:00', 33),
  (1, 4, 'We notified the municipality and moved the drills to the covered gym for now.', '2026-11-06 09:00:00', 39),
  (2, 4, 'The municipal team will repair the pitch surface during the first week of December.', '2026-11-12 11:30:00', 39),
  (1, 6, 'No problem. The session is moved to Thursdays starting this week.', '2026-03-10 07:55:00', 33),
  (1, 7, 'Please wear waterproof boots, we can lend you a pair. We will also check the forecast before each survey day.', '2026-11-16 09:00:00', 35);

-- Supervising
INSERT INTO supervising (supervisor_id, supervisee_id, start_date) VALUES
  (38, 9, '2026-02-03'),
  (31, 10, '2026-02-04'),
  (29, 11, '2026-02-07'),
  (33, 12, '2026-01-26'),
  (40, 13, '2026-02-21'),
  (36, 14, '2026-02-05'),
  (32, 15, '2026-02-11'),
  (37, 16, '2026-02-09'),
  (29, 17, '2026-10-07'),
  (31, 18, '2026-10-03'),
  (33, 19, '2026-09-29'),
  (35, 20, '2026-10-10'),
  (39, 21, '2026-10-01'),
  (40, 22, '2026-10-04'),
  (40, 23, '2026-10-11'),
  (33, 24, '2026-10-13');

-- Conversations
INSERT INTO conversation (conv_id, conv_type, conv_created_at) VALUES
  (1, 'Direct', '2026-02-02 09:12:00'),
  (2, 'Direct', '2026-09-20 11:02:00'),
  (3, 'Group', '2026-09-15 09:00:00'),
  (4, 'Direct', '2026-11-05 17:20:00'),
  (5, 'Direct', '2026-10-05 14:00:00'),
  (6, 'Direct', '2026-02-09 18:40:00'),
  (7, 'Direct', '2026-11-22 09:40:00');

-- Conversation participants
INSERT INTO conv_participation (user_id, conv_id, joined_at) VALUES
  (11, 1, '2026-02-02 09:12:00'),
  (29, 1, '2026-02-02 09:12:00'),
  (17, 2, '2026-09-20 11:02:00'),
  (2, 2, '2026-09-20 11:02:00'),
  (2, 3, '2026-09-15 09:00:00'),
  (3, 3, '2026-09-15 09:00:00'),
  (8, 3, '2026-09-15 09:00:00'),
  (29, 3, '2026-09-15 09:05:00'),
  (31, 3, '2026-09-15 09:10:00'),
  (33, 3, '2026-09-15 09:12:00'),
  (40, 3, '2026-09-15 09:20:00'),
  (21, 4, '2026-11-05 17:20:00'),
  (39, 4, '2026-11-05 17:20:00'),
  (25, 5, '2026-10-05 14:00:00'),
  (8, 5, '2026-10-05 14:00:00'),
  (15, 6, '2026-02-09 18:40:00'),
  (32, 6, '2026-02-09 18:40:00'),
  (22, 7, '2026-11-22 09:40:00'),
  (40, 7, '2026-11-22 09:40:00');

-- Messages
INSERT INTO message (msg_body, msg_read_at, msg_sent_at, conv_id, user_id) VALUES
  ('Good morning Mrs. Bouchta, I am Yassine Mekouar, the CIP student assigned to the reforestation project. Where should we meet on Saturday?', '2026-02-02 09:40:00', '2026-02-02 09:12:00', 1, 11),
  ('Welcome Yassine! Meet us at the Michlifen forest entrance at 9:00. Please wear sturdy shoes and bring water.', '2026-02-02 10:02:00', '2026-02-02 09:45:00', 1, 29),
  ('Perfect, thank you. I will be there.', '2026-02-02 10:20:00', '2026-02-02 10:05:00', 1, 11),
  ('Hello Mr. Alaoui, I applied to the school awareness project. When will I know the decision?', '2026-09-20 13:15:00', '2026-09-20 11:02:00', 2, 17),
  ('Hello Zakaria, partners usually review applications within a week. I will let you know here as soon as there is a decision.', '2026-09-20 13:45:00', '2026-09-20 13:30:00', 2, 2),
  ('Good news: Association Ifrane Environnement accepted your application. Please contact Mrs. Bouchta to schedule your orientation.', '2026-09-24 10:55:00', '2026-09-24 10:20:00', 2, 2),
  ('Reminder to all partners: Fall 2026 timesheets should be signed before the end of November.', '2026-11-02 09:30:00', '2026-11-02 09:00:00', 3, 2),
  ('Understood. Our students will submit this week.', '2026-11-02 10:12:00', '2026-11-02 10:10:00', 3, 31),
  ('Noted. Could the CIP office share the signature template again?', '2026-11-02 11:20:00', '2026-11-02 11:00:00', 3, 40),
  ('Sure, I have just sent it to your email, Mrs. Hamdaoui.', '2026-11-02 12:00:00', '2026-11-02 11:25:00', 3, 3),
  ('Hello Coach, I noticed holes on the field during Thursday practice. Should I report it?', '2026-11-05 18:00:00', '2026-11-05 17:20:00', 4, 21),
  ('Thanks Adam. Please submit a formal issue report on the platform so we can contact the municipality.', '2026-11-05 18:20:00', '2026-11-05 18:05:00', 4, 39),
  ('Done, I attached photos.', '2026-11-06 07:50:00', '2026-11-05 18:30:00', 4, 21),
  ('Hello, my application for the biodiversity project is still pending. Is anything missing?', '2026-10-05 15:10:00', '2026-10-05 14:00:00', 5, 25),
  ('Hello Bilal, the Foundation has not reviewed it yet. I will follow up with them this week.', '2026-10-05 15:45:00', '2026-10-05 15:20:00', 5, 8),
  ('Thank you very much.', NULL, '2026-10-05 15:50:00', 5, 25),
  ('Good morning Dr. Lamrani, I am available on Wednesday mornings. Is 9:00 fine?', '2026-02-10 08:00:00', '2026-02-09 18:40:00', 6, 15),
  ('Yes, Wednesday at 9:00 works. Please bring your AUI student ID.', '2026-02-10 08:40:00', '2026-02-10 08:15:00', 6, 32),
  ('Good morning, I cannot open the inventory spreadsheet with my AUI account.', NULL, '2026-11-22 09:40:00', 7, 22),
  ('I will share it with your AUI email right now.', NULL, '2026-11-22 09:50:00', 7, 40);

-- Notifications
INSERT INTO notification (user_id, notif_content, notif_is_read, notif_created_at) VALUES
  (9, 'Your application to Digital Literacy Workshops for Youth (Fes Digital Hub) has been accepted.', TRUE, '2026-01-27 10:16:00'),
  (11, 'Your application to Cedar Reforestation and Trail Maintenance has been accepted.', TRUE, '2026-01-29 09:06:00'),
  (26, 'Your application to Patient Reception and Orientation Support was not accepted for Spring 2026.', TRUE, '2026-02-03 09:51:00'),
  (38, 'New application received from Amine Lahlou for Digital Literacy Workshops for Youth.', TRUE, '2026-01-26 16:20:00'),
  (9, 'Your CIP evaluation has been validated by the CIP office.', TRUE, '2026-05-11 15:00:00'),
  (9, 'Your course access request has been granted by the Registrar''s Office.', TRUE, '2026-05-15 14:31:00'),
  (16, 'Your evaluation from Cooperative Feminine de Tissage de Timahdite is waiting for validation by the CIP office.', FALSE, '2026-05-12 10:00:00'),
  (17, 'Your application to Environmental Awareness in Local Schools has been accepted.', TRUE, '2026-09-24 10:01:00'),
  (18, 'Your application to Weekend Arts and Recreation Workshops has been accepted.', TRUE, '2026-09-25 11:21:00'),
  (19, 'Your application to Primary Math Support Groups has been accepted.', TRUE, '2026-09-22 09:41:00'),
  (20, 'Your application to Cedar Forest Biodiversity Monitoring has been accepted.', TRUE, '2026-10-02 14:16:00'),
  (21, 'Your application to Adapted Sports Sessions Assistant has been accepted.', TRUE, '2026-09-28 16:01:00'),
  (22, 'Your application to Food Warehouse Logistics Support has been accepted.', TRUE, '2026-09-29 10:31:00'),
  (23, 'Your application to Food Warehouse Logistics Support has been accepted.', TRUE, '2026-09-29 10:46:00'),
  (24, 'Your application to Primary Math Support Groups has been accepted.', TRUE, '2026-09-30 15:26:00'),
  (27, 'Your application to Environmental Awareness in Local Schools was not accepted for Fall 2026.', TRUE, '2026-09-26 12:01:00'),
  (25, 'Your application to Cedar Forest Biodiversity Monitoring is still under review.', FALSE, '2026-10-05 15:46:00'),
  (26, 'Your application to Adapted Sports Sessions Assistant is still under review.', FALSE, '2026-10-12 09:00:00'),
  (31, 'Timesheet submitted by Meryem Chafiq is waiting for your signature.', FALSE, '2026-11-16 18:00:00'),
  (33, 'Timesheet submitted by Rania Slaoui is waiting for your signature.', FALSE, '2026-11-20 08:00:00'),
  (21, 'There is a new reply on your issue report ''Uneven surface on the training field''.', TRUE, '2026-11-06 09:01:00'),
  (21, 'There is a new reply on your issue report ''Uneven surface on the training field''.', FALSE, '2026-11-12 11:31:00'),
  (40, 'New issue reported by Lina Kettani: Cannot open the shared inventory spreadsheet.', FALSE, '2026-11-22 09:36:00'),
  (35, 'New issue reported by Ghita Benjelloun: Muddy trail during survey.', TRUE, '2026-11-15 10:21:00'),
  (2, 'Evaluation for Hiba Skalli is still pending validation.', FALSE, '2026-11-09 08:30:00'),
  (3, 'Reminder: certification for 10 Fall 2026 opportunities expires on 31 January 2027.', FALSE, '2026-11-16 08:00:00');

-- Audit log
INSERT INTO audit_log (action, entity_type, old_value, new_value, logged_at, user_id) VALUES
  ('APPROVE', 'certification', 'certif_status=Pending', 'certif_status=Approved', '2025-12-10 09:20:00', 2),
  ('UPDATE', 'institution', 'verification_status=Pending', 'verification_status=Verified', '2023-11-03 11:00:00', 3),
  ('DECIDE', 'application', 'status=Pending', 'status=Accepted', '2026-01-27 10:15:00', 38),
  ('DECIDE', 'application', 'status=Pending', 'status=Rejected', '2026-02-03 09:50:00', 32),
  ('SIGN', 'timesheet', 'status=Submitted', 'status=Signed', '2026-11-18 16:10:00', 33),
  ('VALIDATE', 'evaluation', 'validation_status=Pending', 'validation_status=Validated', '2026-05-12 14:05:00', 3),
  ('CREATE', 'issue_report', NULL, 'issue_id=4; severity=High', '2026-11-05 17:10:00', 21),
  ('UPDATE', 'issue_report', 'issue_status=Open', 'issue_status=In Progress', '2026-11-06 09:00:00', 39),
  ('CREATE', 'application', NULL, 'applicant_id=25; institution_id=5; opp_num=1', '2026-10-04 12:40:00', 25),
  ('UPDATE', 'application', 'status=Pending', 'status=Withdrawn', '2026-09-30 19:15:00', 28),
  ('PROCESS', 'course_access_grant', 'grant_status=Pending', 'grant_status=Granted', '2026-05-15 14:30:00', 4),
  ('LOGIN', 'user', NULL, NULL, '2026-09-20 10:58:00', 17),
  ('UPDATE', 'opportunity', 'capacity=3', 'capacity=4', '2026-07-02 10:30:00', 39),
  ('REJECT', 'certification', 'certif_status=Pending', 'certif_status=Rejected', '2026-07-20 11:45:00', 2),
  ('APPROVE', 'timesheet', 'status=Signed', 'status=Approved', '2026-04-11 09:30:00', 2),
  ('CREATE', 'user', NULL, 'role=student; email=a.lahlou@aui.ma', '2023-08-28 09:00:00', 8);














