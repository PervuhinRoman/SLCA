--
-- PostgreSQL database dump
--

-- Dumped from database version 16.2
-- Dumped by pg_dump version 16.2

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_logs (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    occurred_at timestamp with time zone DEFAULT now() NOT NULL,
    operation character varying(64) NOT NULL,
    object_type character varying(64) NOT NULL,
    object_id uuid NOT NULL,
    result character varying(16) NOT NULL,
    CONSTRAINT ck_audit_logs_operation_not_blank CHECK (((length(TRIM(BOTH FROM operation)) > 0) AND (length(TRIM(BOTH FROM object_type)) > 0))),
    CONSTRAINT ck_audit_logs_result CHECK (((result)::text = ANY ((ARRAY['success'::character varying, 'failure'::character varying])::text[])))
);


--
-- Name: curriculum_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.curriculum_items (
    id uuid NOT NULL,
    discipline_id uuid NOT NULL,
    specialty character varying(128) NOT NULL,
    semester integer NOT NULL,
    hours integer NOT NULL,
    reporting_form character varying(64) NOT NULL,
    CONSTRAINT ck_curriculum_items_hours_positive CHECK ((hours > 0)),
    CONSTRAINT ck_curriculum_items_reporting_form_not_blank CHECK ((length(TRIM(BOTH FROM reporting_form)) > 0)),
    CONSTRAINT ck_curriculum_items_semester_positive CHECK ((semester > 0)),
    CONSTRAINT ck_curriculum_items_specialty_not_blank CHECK ((length(TRIM(BOTH FROM specialty)) > 0))
);


--
-- Name: disciplines; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.disciplines (
    id uuid NOT NULL,
    name character varying(128) NOT NULL,
    CONSTRAINT ck_disciplines_name_not_blank CHECK ((length(TRIM(BOTH FROM name)) > 0))
);


--
-- Name: grades; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.grades (
    id uuid NOT NULL,
    student_id uuid NOT NULL,
    discipline_id uuid NOT NULL,
    academic_year integer NOT NULL,
    semester integer NOT NULL,
    value integer NOT NULL,
    CONSTRAINT ck_grades_academic_year CHECK (((academic_year >= 1) AND (academic_year <= 9998))),
    CONSTRAINT ck_grades_semester CHECK ((semester = ANY (ARRAY[1, 2]))),
    CONSTRAINT ck_grades_value CHECK (((value >= 2) AND (value <= 5)))
);


--
-- Name: refresh_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.refresh_sessions (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    token_digest character varying(64) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    CONSTRAINT ck_refresh_sessions_digest_format CHECK (((token_digest)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT ck_refresh_sessions_expiry CHECK ((expires_at > created_at)),
    CONSTRAINT ck_refresh_sessions_revocation CHECK (((revoked_at IS NULL) OR (revoked_at >= created_at)))
);


--
-- Name: students; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.students (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    last_name character varying(100) NOT NULL,
    first_name character varying(100) NOT NULL,
    patronymic character varying(100),
    admission_year integer NOT NULL,
    education_form character varying(64) NOT NULL,
    group_name character varying(64) NOT NULL,
    CONSTRAINT ck_students_admission_year CHECK (((admission_year >= 1) AND (admission_year <= 9999))),
    CONSTRAINT ck_students_name_not_blank CHECK (((length(TRIM(BOTH FROM last_name)) > 0) AND (length(TRIM(BOTH FROM first_name)) > 0))),
    CONSTRAINT ck_students_study_not_blank CHECK (((length(TRIM(BOTH FROM education_form)) > 0) AND (length(TRIM(BOTH FROM group_name)) > 0)))
);


--
-- Name: teachers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.teachers (
    user_id uuid NOT NULL
);


--
-- Name: teaching_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.teaching_assignments (
    id uuid NOT NULL,
    teacher_id uuid NOT NULL,
    discipline_id uuid NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id uuid NOT NULL,
    login character varying(128) NOT NULL,
    password_hash character varying(512) NOT NULL,
    role character varying(20) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    auth_version integer DEFAULT 0 NOT NULL,
    password_reset_pending boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_users_hash_not_blank CHECK ((length(TRIM(BOTH FROM password_hash)) > 0)),
    CONSTRAINT ck_users_login_not_blank CHECK ((length(TRIM(BOTH FROM login)) > 0)),
    CONSTRAINT ck_users_role CHECK (((role)::text = ANY ((ARRAY['student'::character varying, 'teacher'::character varying, 'administrator'::character varying])::text[])))
);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: audit_logs pk_audit_logs; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT pk_audit_logs PRIMARY KEY (id);


--
-- Name: curriculum_items pk_curriculum_items; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.curriculum_items
    ADD CONSTRAINT pk_curriculum_items PRIMARY KEY (id);


--
-- Name: disciplines pk_disciplines; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.disciplines
    ADD CONSTRAINT pk_disciplines PRIMARY KEY (id);


--
-- Name: grades pk_grades; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grades
    ADD CONSTRAINT pk_grades PRIMARY KEY (id);


--
-- Name: refresh_sessions pk_refresh_sessions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refresh_sessions
    ADD CONSTRAINT pk_refresh_sessions PRIMARY KEY (id);


--
-- Name: students pk_students; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT pk_students PRIMARY KEY (id);


--
-- Name: teachers pk_teachers; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teachers
    ADD CONSTRAINT pk_teachers PRIMARY KEY (user_id);


--
-- Name: teaching_assignments pk_teaching_assignments; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_assignments
    ADD CONSTRAINT pk_teaching_assignments PRIMARY KEY (id);


--
-- Name: users pk_users; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT pk_users PRIMARY KEY (id);


--
-- Name: disciplines uq_disciplines_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.disciplines
    ADD CONSTRAINT uq_disciplines_name UNIQUE (name);


--
-- Name: refresh_sessions uq_refresh_sessions_token_digest; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refresh_sessions
    ADD CONSTRAINT uq_refresh_sessions_token_digest UNIQUE (token_digest);


--
-- Name: students uq_students_user_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT uq_students_user_id UNIQUE (user_id);


--
-- Name: teaching_assignments uq_teaching_assignments_teacher_discipline; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_assignments
    ADD CONSTRAINT uq_teaching_assignments_teacher_discipline UNIQUE (teacher_id, discipline_id);


--
-- Name: users uq_users_login; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_login UNIQUE (login);


--
-- Name: ix_audit_logs_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_user_id ON public.audit_logs USING btree (user_id);


--
-- Name: ix_curriculum_items_discipline_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_curriculum_items_discipline_id ON public.curriculum_items USING btree (discipline_id);


--
-- Name: ix_grades_discipline_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_grades_discipline_id ON public.grades USING btree (discipline_id);


--
-- Name: ix_grades_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_grades_student_id ON public.grades USING btree (student_id);


--
-- Name: ix_refresh_sessions_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_refresh_sessions_expires_at ON public.refresh_sessions USING btree (expires_at);


--
-- Name: ix_refresh_sessions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_refresh_sessions_user_id ON public.refresh_sessions USING btree (user_id);


--
-- Name: ix_teaching_assignments_discipline_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_teaching_assignments_discipline_id ON public.teaching_assignments USING btree (discipline_id);


--
-- Name: audit_logs fk_audit_logs_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT fk_audit_logs_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: curriculum_items fk_curriculum_items_discipline_id_disciplines; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.curriculum_items
    ADD CONSTRAINT fk_curriculum_items_discipline_id_disciplines FOREIGN KEY (discipline_id) REFERENCES public.disciplines(id) ON DELETE RESTRICT;


--
-- Name: grades fk_grades_discipline_id_disciplines; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grades
    ADD CONSTRAINT fk_grades_discipline_id_disciplines FOREIGN KEY (discipline_id) REFERENCES public.disciplines(id) ON DELETE RESTRICT;


--
-- Name: grades fk_grades_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.grades
    ADD CONSTRAINT fk_grades_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;


--
-- Name: refresh_sessions fk_refresh_sessions_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.refresh_sessions
    ADD CONSTRAINT fk_refresh_sessions_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: students fk_students_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT fk_students_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: teachers fk_teachers_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teachers
    ADD CONSTRAINT fk_teachers_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: teaching_assignments fk_teaching_assignments_discipline_id_disciplines; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_assignments
    ADD CONSTRAINT fk_teaching_assignments_discipline_id_disciplines FOREIGN KEY (discipline_id) REFERENCES public.disciplines(id) ON DELETE RESTRICT;


--
-- Name: teaching_assignments fk_teaching_assignments_teacher_id_teachers; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_assignments
    ADD CONSTRAINT fk_teaching_assignments_teacher_id_teachers FOREIGN KEY (teacher_id) REFERENCES public.teachers(user_id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--
