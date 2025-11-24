this is v1 of educational rag bot

### things to do --

- create a easy route for embedding processing
- add celery to offload easyocr to local endpoint
- expose redis to host or tunnel

### supabase setup

- create a table `course_chunks` with a `vector(384)` column for embeddings. example ddl:
	```sql
	create extension if not exists vector;

	create table if not exists course_chunks (
		chunk_id uuid primary key,
		filename text not null,
		page integer not null,
		chunk_index integer not null,
		content text not null,
		metadata jsonb not null,
		embedding vector(384) not null,
		checksum text not null,
		created_at timestamptz default now()
	);

	create index if not exists course_chunks_filename_idx on course_chunks (filename);
	create index if not exists course_chunks_embedding_idx on course_chunks using ivfflat (embedding vector_cosine_ops) with (lists = 100);
	```
- add the similarity rpc that the api expects:
	```sql
	create or replace function match_course_chunks(
		query_embedding vector(384),
		match_count int default 3
	) returns table (
		chunk_id uuid,
		filename text,
		page integer,
		chunk_index integer,
		content text,
		metadata jsonb,
		similarity float
	) language plpgsql as $$
	begin
		return query
		select
			c.chunk_id,
			c.filename,
			c.page,
			c.chunk_index,
			c.content,
			c.metadata,
			1 - (c.embedding <=> query_embedding) as similarity
		from course_chunks c
		order by c.embedding <=> query_embedding
		limit match_count;
	end;
	$$;
	```
- set backend env vars `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (or `SUPABASE_ANON_KEY` for read-only usage) so the loader can connect.
- optionally set `FORCE_REINDEX=true` before starting the api to rebuild embeddings for all stored files.
- rerun `pip install -r backend/requirements.txt` after updating dependencies.
