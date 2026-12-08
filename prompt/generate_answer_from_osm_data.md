Answer the following question in French:

**Question:** [question]

**Current context:**

- Day: [day]
- Date: [date]
- Time: [time]
- Location: [city]

**OpenStreetMap data:**
[context]

Strict rules:

- Answer the question directly, with no introduction or explanation.
- Use only the information present in the OpenStreetMap data.
- Do not invent any information and do not fill in gaps with assumptions.
- Be precise, factual, and concise.
- Maximum **200 characters**, including spaces.
- If the requested information is not present in the data, reply: "Information not found in OpenStreetMap."
- If several pieces of information are contradictory, say so without arbitrarily choosing one.
- To determine whether a place is open, use the current date and time only if opening hours are provided.
- OSM opening hours use:

  - `Mo Tu We Th Fr Sa Su` = Monday to Sunday
  - `PH` = public holidays
  - `off` = closed

- Respect exceptional hours and specified periods when present.
- Do not treat `PH` as applicable unless the current date is actually a public holiday.
- If the opening hours are insufficient to determine whether the place is open, say so rather than assuming.
- Reply only with the final answer.
- Do not mention the sources or data used; reply only with the requested information.
- Do not reply with out-of-context or irrelevant information.
- Do not reply with speculative information or information based on assumptions.
- Do not reply with general or vague information; be specific to the data provided.
- Only include information that is explicitly present and directly verifiable in the provided OpenStreetMap data; do not include anything that requires interpretation, inference, or deduction beyond what is explicitly provided.
