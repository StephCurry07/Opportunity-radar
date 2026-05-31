# Opportunity Radar - TODO

## Backend
- [x] Create `feeds/feeds.jsonl` (starter normalized ecosystem opportunities)
- [x] Implement `backend/services/collision_service.py` (load feeds.jsonl, build a single Gemini prompt, return ranked top_3 + top_opportunity + project_idea)
- [x] Refactor `backend/services/analyzer.py` to call `collision_service` and keep response shape compatible with the frontend
- [x] Verify `POST /analyze` still works


## Frontend
- [ ] If needed, adjust `frontend/app/page.tsx` to match response shape (should stay compatible)
- [ ] Verify UI renders without runtime errors

