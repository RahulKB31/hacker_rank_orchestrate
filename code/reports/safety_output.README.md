# safety_output.csv

Insurance file, not the submission. Produced by `.venv/bin/python code/main.py --no-llm`: the base
decision engine on every scored request, with template narratives, written by
`serialization/csv_writer.py` and checked by every hard gate in `core/validator.py` (500/500 rows, 0 failures).
Request-text rules (typed constraints such as whole blocks, shared caps, worst-case rates, projected options, value terms, creative requirements and test prices) are not applied in this file, because extracting them needs the LLM.
