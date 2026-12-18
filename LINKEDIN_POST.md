Last week I went on a trip to Araku. Beautiful place. 🌄

The journey had one moment I keep thinking about. I'm a Tamil guy, and the people at the railway station spoke Telugu. I asked for help in Tamil. The lady at the counter answered in Telugu. We tried Hindi. Neither of us was comfortable.

I didn't get my answer. She couldn't explain. Both of us got frustrated, and neither of us had done anything wrong. We just didn't share a language.

That happens thousands of times a day across India. I build AI systems for production at work, so I tried to solve this one too. I hope it helps.

Meet Saathi (साथी, "companion"): a multilingual help desk for railway stations.

🗣️ Counter Bridge: the traveller speaks Tamil, the staff member hears Telugu, and the reply comes back in Tamil, spoken aloud. A face-to-face mode flips half the screen so one phone on the counter works for both people.

🧭 Ask Saathi: travellers ask the station directly ("Which platform for the Hyderabad train? I'm late!") and get a calm answer in their own language.

😌 Tone coach: when a traveller is anxious or upset, the staff member gets one short tip in their own language, like "Give the platform number first, then reassure them."

How it works:
• Translator agent keeps train numbers, platforms and times as digits, so they can't be mistranslated
• Station tools look up trains and facilities; the answer agent may only use those facts
• A verifier checks every number in the answer against the facts (even in Devanagari or Tamil digits). If the model invents a platform, the answer is rewritten. If it still can't be grounded, a human takes over.
• 12 languages: Tamil, Telugu, Hindi, Kannada, Malayalam, Marathi, Bengali, Gujarati, Punjabi, Odia, Urdu, English
• Runs on a local Gemma 4 model via Ollama: free, and travellers' words never leave the station

Built with Python, FastAPI, Gemma 4, Ollama and the browser's speech APIs, with 14 automated tests. The station data in the demo is made up; next step is live train status.

▶️ Demo (real run): https://youtu.be/1KBgQ_dbWnI
💻 Code: https://github.com/radhirsh/saathi

Have you ever been stuck at a counter because of language? I'd love to hear your story 👇

#AI #AgenticAI #MultilingualAI #IndianRailways #Gemma #Accessibility #BuildInPublic
