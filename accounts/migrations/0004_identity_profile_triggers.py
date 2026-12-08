from django.db import migrations


STUDENT_INSERT = """
CREATE TRIGGER student_profile_identity_insert
BEFORE INSERT ON students_studentprofile
BEGIN
    SELECT CASE WHEN NEW.student_id IS NOT NULL AND NEW.student_id <> '' AND
        (length(NEW.student_id) <> 4 OR substr(NEW.student_id, 1, 1) <> 'S' OR substr(NEW.student_id, 2) GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid student ID') END;
    SELECT CASE WHEN NEW.student_id IS NOT NULL AND NEW.student_id <> '' AND EXISTS
        (SELECT 1 FROM teachers_teacherprofile WHERE staff_id = NEW.student_id)
        THEN RAISE(ABORT, 'duplicate account ID') END;
    SELECT CASE WHEN NEW.phone <> '' AND
        (length(NEW.phone) <> 11 OR substr(NEW.phone, 1, 2) <> '03' OR NEW.phone GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid phone number') END;
    SELECT CASE WHEN NEW.phone <> '' AND EXISTS
        (SELECT 1 FROM students_studentprofile WHERE phone = NEW.phone UNION ALL SELECT 1 FROM teachers_teacherprofile WHERE phone = NEW.phone)
        THEN RAISE(ABORT, 'duplicate phone number') END;
END;
"""

STUDENT_UPDATE = """
CREATE TRIGGER student_profile_identity_update
BEFORE UPDATE OF student_id, phone ON students_studentprofile
BEGIN
    SELECT CASE WHEN NEW.student_id IS NOT OLD.student_id AND NEW.student_id IS NOT NULL AND NEW.student_id <> '' AND
        (length(NEW.student_id) <> 4 OR substr(NEW.student_id, 1, 1) <> 'S' OR substr(NEW.student_id, 2) GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid student ID') END;
    SELECT CASE WHEN NEW.student_id IS NOT OLD.student_id AND NEW.student_id IS NOT NULL AND NEW.student_id <> '' AND EXISTS
        (SELECT 1 FROM teachers_teacherprofile WHERE staff_id = NEW.student_id)
        THEN RAISE(ABORT, 'duplicate account ID') END;
    SELECT CASE WHEN NEW.phone IS NOT OLD.phone AND NEW.phone <> '' AND
        (length(NEW.phone) <> 11 OR substr(NEW.phone, 1, 2) <> '03' OR NEW.phone GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid phone number') END;
    SELECT CASE WHEN NEW.phone IS NOT OLD.phone AND NEW.phone <> '' AND EXISTS
        (SELECT 1 FROM students_studentprofile WHERE phone = NEW.phone AND id <> NEW.id UNION ALL SELECT 1 FROM teachers_teacherprofile WHERE phone = NEW.phone)
        THEN RAISE(ABORT, 'duplicate phone number') END;
END;
"""

TEACHER_INSERT = """
CREATE TRIGGER teacher_profile_identity_insert
BEFORE INSERT ON teachers_teacherprofile
BEGIN
    SELECT CASE WHEN NEW.staff_id IS NOT NULL AND NEW.staff_id <> '' AND
        (length(NEW.staff_id) <> 4 OR substr(NEW.staff_id, 1, 1) <> 'T' OR substr(NEW.staff_id, 2) GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid teacher staff ID') END;
    SELECT CASE WHEN NEW.staff_id IS NOT NULL AND NEW.staff_id <> '' AND EXISTS
        (SELECT 1 FROM students_studentprofile WHERE student_id = NEW.staff_id)
        THEN RAISE(ABORT, 'duplicate account ID') END;
    SELECT CASE WHEN NEW.phone <> '' AND
        (length(NEW.phone) <> 11 OR substr(NEW.phone, 1, 2) <> '03' OR NEW.phone GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid phone number') END;
    SELECT CASE WHEN NEW.phone <> '' AND EXISTS
        (SELECT 1 FROM teachers_teacherprofile WHERE phone = NEW.phone UNION ALL SELECT 1 FROM students_studentprofile WHERE phone = NEW.phone)
        THEN RAISE(ABORT, 'duplicate phone number') END;
END;
"""

TEACHER_UPDATE = """
CREATE TRIGGER teacher_profile_identity_update
BEFORE UPDATE OF staff_id, phone ON teachers_teacherprofile
BEGIN
    SELECT CASE WHEN NEW.staff_id IS NOT OLD.staff_id AND NEW.staff_id IS NOT NULL AND NEW.staff_id <> '' AND
        (length(NEW.staff_id) <> 4 OR substr(NEW.staff_id, 1, 1) <> 'T' OR substr(NEW.staff_id, 2) GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid teacher staff ID') END;
    SELECT CASE WHEN NEW.staff_id IS NOT OLD.staff_id AND NEW.staff_id IS NOT NULL AND NEW.staff_id <> '' AND EXISTS
        (SELECT 1 FROM students_studentprofile WHERE student_id = NEW.staff_id)
        THEN RAISE(ABORT, 'duplicate account ID') END;
    SELECT CASE WHEN NEW.phone IS NOT OLD.phone AND NEW.phone <> '' AND
        (length(NEW.phone) <> 11 OR substr(NEW.phone, 1, 2) <> '03' OR NEW.phone GLOB '*[^0-9]*')
        THEN RAISE(ABORT, 'invalid phone number') END;
    SELECT CASE WHEN NEW.phone IS NOT OLD.phone AND NEW.phone <> '' AND EXISTS
        (SELECT 1 FROM teachers_teacherprofile WHERE phone = NEW.phone AND id <> NEW.id UNION ALL SELECT 1 FROM students_studentprofile WHERE phone = NEW.phone)
        THEN RAISE(ABORT, 'duplicate phone number') END;
END;
"""

class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0003_alter_user_options'),
        ('students', '0002_alter_studentprofile_student_id'),
        ('teachers', '0002_alter_teacherprofile_staff_id'),
    ]

    operations = [
        migrations.RunSQL(
            sql=[STUDENT_INSERT, STUDENT_UPDATE, TEACHER_INSERT, TEACHER_UPDATE],
            reverse_sql=[
                'DROP TRIGGER IF EXISTS student_profile_identity_insert',
                'DROP TRIGGER IF EXISTS student_profile_identity_update',
                'DROP TRIGGER IF EXISTS teacher_profile_identity_insert',
                'DROP TRIGGER IF EXISTS teacher_profile_identity_update',
            ],
        ),
    ]
