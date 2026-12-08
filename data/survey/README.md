# MealMind DU student food survey 2026: responses

`du_food_survey_2026_responses.csv`: the 51 responses to the MealMind Google Form
(wave 1: 29 September – 1 October 2026, wave 2: 6–7 December 2026), exactly as exported but
**without the respondent-name column**. Cell whitespace is trimmed; nothing else is changed.

- A convenience sample of 51 University of Dhaka students (wave 1 mostly CSE). It is not
  representative of all DU students. Cite it as "51 surveyed DU students (convenience sample)".
- The numbers used by the app (default weights, budget, walking time, mode order, the
  `/about/survey` page) come from the aggregate summary
  `services/api/src/mealmind_api/modules/survey/data/du_food_survey_2026_summary.json`,
  rebuilt with `make survey-build`. Methods: `docs/SURVEY.md`.
- Answers about named real places are opinions of individual respondents. They are never turned
  into ratings, reviews or hygiene values for those places.
