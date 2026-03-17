require('dotenv').config();
const { Pool } = require('pg');

const dbPassword = process.env.DB_PASSWORD || "postgres";
const targetDb = process.env.DB_NAME || "interview_db";

console.log(
  "Database connecting to:",
  targetDb,
  "as user:",
  process.env.DB_USER || "postgres",
  "(Password set:",
  !!dbPassword,
  ")"
);

// Function to ensure database exists
const ensureDatabaseExists = async () => {
  const tempPool = new Pool({
    host: process.env.DB_HOST || "postgres",
    user: process.env.DB_USER || "postgres",
    password: String(dbPassword),
    database: "postgres",
    port: parseInt(process.env.DB_PORT || "5432"),
  });

  try {
    const res = await tempPool.query(
      `SELECT 1 FROM pg_database WHERE datname = $1`,
      [targetDb]
    );

    if (res.rowCount === 0) {
      console.log(`Database "${targetDb}" not found. Creating...`);
      await tempPool.query(`CREATE DATABASE "${targetDb}"`);
      console.log(`Database "${targetDb}" created successfully.`);
    }
  } catch (err) {
    console.error("Error checking/creating database:", err.message);
  } finally {
    await tempPool.end();
  }
};

const pool = new Pool({
  host: process.env.DB_HOST || "postgres",
  user: process.env.DB_USER || "postgres",
  password: String(dbPassword),
  database: targetDb,
  port: parseInt(process.env.DB_PORT || "5432"),
});

const initDb = async () => {
  await ensureDatabaseExists();

  const tables = [
    `CREATE TABLE IF NOT EXISTS public.users (
        id SERIAL PRIMARY KEY,
        username VARCHAR NOT NULL,
        email VARCHAR UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name VARCHAR NOT NULL,
        created_at TIMESTAMPTZ DEFAULT now()
    );`,

    `CREATE TABLE IF NOT EXISTS public.interview_sessions (
        id SERIAL PRIMARY KEY,
        user_id integer NOT NULL REFERENCES public.users(id),
        start_time TIMESTAMPTZ DEFAULT now() NOT NULL,
        end_time TIMESTAMPTZ,
        total_risk_score numeric(5,2) DEFAULT 0.00,
        status VARCHAR DEFAULT 'IN_PROGRESS'
    );`,

    `CREATE TABLE IF NOT EXISTS public.face_pose_events (
        id SERIAL PRIMARY KEY,
        session_id integer NOT NULL REFERENCES public.interview_sessions(id),
        "timestamp" TIMESTAMPTZ DEFAULT now(),
        event_type VARCHAR NOT NULL,
        duration_ms integer DEFAULT 0,
        severity_score integer DEFAULT 1
    );`,

    `CREATE TABLE IF NOT EXISTS public.object_detection_events (
        id SERIAL PRIMARY KEY,
        session_id integer NOT NULL REFERENCES public.interview_sessions(id),
        "timestamp" TIMESTAMPTZ DEFAULT now(),
        object_detected VARCHAR NOT NULL,
        confidence_score numeric(5,2) NOT NULL,
        snapshot_url TEXT
    );`,

    `CREATE TABLE IF NOT EXISTS public.audio_transcripts (
        id SERIAL PRIMARY KEY,
        session_id integer NOT NULL REFERENCES public.interview_sessions(id),
        start_timestamp TIMESTAMPTZ,
        end_timestamp TIMESTAMPTZ,
        text_content TEXT NOT NULL,
        is_multiple_speakers BOOLEAN DEFAULT false
    );`,

    `CREATE TABLE IF NOT EXISTS public.answer_evaluations (
        id SERIAL PRIMARY KEY,
        session_id integer NOT NULL REFERENCES public.interview_sessions(id),
        question_id VARCHAR,
        candidate_answer TEXT,
        ai_relevance_score numeric(5,2),
        ai_feedback TEXT
    );`,
  ];

  try {
    for (const query of tables) {
      await pool.query(query);
    }

    console.log("Database initialized successfully with all tables.");
  } catch (err) {
    console.warn("Database connection failed. Proceeding with Mock Mode enabled.");
    console.debug("DB Connection Error Detail:", err.message);
  }
};

module.exports = {
  query: (text, params) => pool.query(text, params),
  initDb,
};