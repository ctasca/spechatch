# Tasks — 000030: Doctor Diagnostics and CLI Incubator Auto-Sync

- [x] Implement `src/spechatch/doctor.py` (`DoctorCheck`, `DoctorReport`, `run_doctor`)
- [x] Add `spechatch doctor` CLI command and `spechatch_doctor` MCP tool
- [x] Wire `SPECHATCH_INCUBATOR_AUTO_SYNC` + `--local` opt-out + graceful offline fallback into `new`, `promote`, `roadmap sync`, `step`, and `test`
- [x] Add `COMMAND_DOCS["doctor"]` in `src/spechatch/manpage.py` and update `README.md`
- [x] Add comprehensive tests in `tests/test_doctor_and_cli_auto_sync.py`
