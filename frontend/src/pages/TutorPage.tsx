import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Globe, GraduationCap, Send, Sparkles, Wand2 } from "lucide-react";
import { Button } from "@/components/common/Button";
import { Card, CardBody, CardHeader } from "@/components/common/Card";
import { PageHeader, StepGate } from "@/components/common/PageHeader";
import { ErrorState } from "@/components/common/States";
import { TutorMessageCard } from "@/components/tutor/TutorMessageCard";
import { TutorHistory } from "@/components/tutor/TutorHistoryCard";
import { useLearner } from "@/hooks/useLearner";
import { toFriendlyError } from "@/services/api";
import { getRoadmap } from "@/services/roadmapService";
import { askTutor } from "@/services/tutorService";
import {
  LANGUAGE_OPTIONS,
  languageOptionFor,
  type LanguageCode,
  type TutorResponse,
} from "@/types";

const STARTER_QUESTIONS_BY_LANG: Record<LanguageCode, string[]> = {
  "en-IN": [
    "Explain this in simple terms",
    "Why does this matter in practice?",
    "Walk me through a worked example",
    "What are the common mistakes here?",
  ],
  "hi-IN": [
    "इसे सरल शब्दों में समझाओ",
    "यह व्यवहार में क्यों मायने रखता है?",
    "एक example step-by-step दिखाओ",
    "यहाँ common mistakes क्या हैं?",
  ],
  "bn-IN": [
    "এটা সহজ ভাষায় বোঝাও",
    "এটা বাস্তবে কেন গুরুত্বপূর্ণ?",
    "একটি example ধাপে ধাপে দেখাও",
    "এখানে সাধারণ ভুলগুলো কী কী?",
  ],
  "ta-IN": [
    "இதை எளிய மொழியில் விளக்கு",
    "இது நடைமுறையில் ஏன் முக்கியம்?",
    "ஒரு example-ஐ படிப்படியாகக் காட்டு",
    "இங்கே பொதுவான தவறுகள் என்ன?",
  ],
  "te-IN": [
    "దీన్ని సరళమైన భాషలో వివరించండి",
    "ఇది ప్రాయోగికంగా ఎందుకు ముఖ్యం?",
    "ఒక example ను దశలవారీగా చూపించండి",
    "ఇక్కడ సాధారణ తప్పులు ఏమిటి?",
  ],
  "gu-IN": [
    "આને સરળ શબ્દોમાં સમજાવો",
    "આ પ્રાયોગિક રીતે કેમ મહત્વપૂર્ણ છે?",
    "એક example પગલું-દર-પગલું બતાવો",
    "અહીં સામાન્ય ભૂલો કઈ છે?",
  ],
  "kn-IN": [
    "ಇದನ್ನು ಸರಳ ಪದಗಳಲ್ಲಿ ವಿವರಿಸಿ",
    "ಇದು ಪ್ರಾಯೋಗಿಕವಾಗಿ ಏಕೆ ಮುಖ್ಯ?",
    "ಒಂದು example ಅನ್ನು ಹಂತ ಹಂತವಾಗಿ ತೋರಿಸಿ",
    "ಇಲ್ಲಿನ ಸಾಮಾನ್ಯ ತಪ್ಪುಗಳು ಯಾವುದು?",
  ],
  "ml-IN": [
    "ഇത് ലളിതമായി വിശദീകരിക്കൂ",
    "ഇത് പ്രായോഗികമായി എന്തുകൊണ്ട് പ്രധാനമാണ്?",
    "ഒരു example ഘട്ടം ഘട്ടമായി കാണിക്കൂ",
    "ഇവിടുത്തെ സാധാരണ പിശകുകൾ ഏതൊക്കെ?",
  ],
  "mr-IN": [
    "हे सोप्या शब्दांत समजावून सांगा",
    "हे प्रात्यक्षिकात का महत्त्वाचे आहे?",
    "एक example टप्प्याटप्प्याने दाखवा",
    "येथे सामान्य चुका कोणत्या आहेत?",
  ],
  "pa-IN": [
    "ਇਸਨੂੰ ਸੌਖੇ ਸ਼ਬਦਾਂ ਵਿੱਚ ਸਮਝਾਓ",
    "ਇਹ ਅਮਲੀ ਤੌਰ ਤੇ ਕਿਉਂ ਮਹੱਤਵਪੂਰਨ ਹੈ?",
    "ਇੱਕ example ਕਦਮ-ਦਰ-ਕਦਮ ਦਿਖਾਓ",
    "ਇੱਥੇ ਆਮ ਗਲਤੀਆਂ ਕਿਹੜੀਆਂ ਹਨ?",
  ],
  "od-IN": [
    "ଏହାକୁ ସରଳ ଭାଷାରେ ବୁଝାନ୍ତୁ",
    "ଏହା ବାସ୍ତବରେ କାହିଁକି ଗୁରୁତ୍ୱପୂର୍ଣ୍ଣ?",
    "ଗୋଟିଏ example ପଦକ୍ରମାନୁସାରେ ଦେଖାନ୍ତୁ",
    "ଏଠାରେ ସାଧାରଣ ଭୁଲଗୁଡ଼ିକ କ'ଣ?",
  ],
};

const INPUT_PLACEHOLDERS: Record<LanguageCode, string> = {
  "en-IN": "",
  "hi-IN": "अपना सवाल हिन्दी में या English में पूछें…",
  "bn-IN": "আপনার প্রশ্ন বাংলায় বা English-এ লিখুন…",
  "ta-IN": "உங்கள் கேள்வியை தமிழில் அல்லது English-இல் கேளுங்கள்…",
  "te-IN": "మీ ప్రశ్నను తెలుగులో లేదా Englishలో అడగండి…",
  "gu-IN": "તમારો પ્રશ્ન ગુજરાતીમાં અથવા Englishમાં પૂછો…",
  "kn-IN": "ನಿಮ್ಮ ಪ್ರಶ್ನೆಯನ್ನು ಕನ್ನಡದಲ್ಲಿ ಅಥವಾ Englishನಲ್ಲಿ ಕೇಳಿ…",
  "ml-IN": "നിങ്ങളുടെ ചോദ്യം മലയാളത്തിൽ അല്ലെങ്കിൽ English-ൽ ചോദിക്കൂ…",
  "mr-IN": "तुमचा प्रश्न मराठीत किंवा Englishमध्ये विचारा…",
  "pa-IN": "ਆਪਣਾ ਸਵਾਲ ਪੰਜਾਬੀ ਵਿੱਚ ਜਾਂ English ਵਿੱਚ ਪੁੱਛੋ…",
  "od-IN": "ଆପଣଙ୍କ ପ୍ରଶ୍ନ ଓଡ଼ିଆରେ କିମ୍ବା Englishରେ ପଚାରନ୍ତୁ…",
};

interface Turn {
  key: string;
  question: string;
  response: TutorResponse;
}

interface FailedRequest {
  text: string;
  topic: string;
  language: LanguageCode;
}

export default function TutorPage() {
  const navigate = useNavigate();
  const { learner } = useLearner();

  const [topic, setTopic] = useState("");
  const [question, setQuestion] = useState("");
  const [language, setLanguage] = useState<LanguageCode>("en-IN");
  const [askingLanguage, setAskingLanguage] = useState<LanguageCode>("en-IN");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastFailed, setLastFailed] = useState<FailedRequest | null>(null);
  const [topicOptions, setTopicOptions] = useState<string[]>([]);
  const threadEnd = useRef<HTMLDivElement | null>(null);

  // Topic suggestions come from the learner's own roadmap, so the tutor chat
  // starts inside their plan instead of a generic list.
  useEffect(() => {
    if (!learner) return;
    let cancelled = false;
    (async () => {
      try {
        const roadmap = await getRoadmap(learner.id);
        if (cancelled) return;
        const names = roadmap
          ? Array.from(
              new Set(roadmap.weeks.flatMap((week) => week.topics.map((t) => t.name))),
            )
          : [];
        setTopicOptions(names);
        if (names.length) setTopic(names[0]);
      } catch {
        if (!cancelled) setTopic(learner.topic);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [learner]);

  useEffect(() => {
    threadEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, asking]);

  const selectedLangOption = languageOptionFor(language);
  const canAsk = useMemo(
    () => Boolean(learner) && topic.trim().length > 0,
    [learner, topic],
  );

  async function send(
    text: string,
    opts?: {
      topicOverride?: string;
      languageOverride?: LanguageCode;
      isRetry?: boolean;
    },
  ) {
    const asked = text.trim();
    const targetTopic = (opts?.topicOverride ?? topic).trim();
    const targetLang = opts?.languageOverride ?? language;
    if (!learner || !asked || !targetTopic || asking) return;

    setAsking(true);
    setAskingLanguage(targetLang);
    setError(null);
    try {
      const response = await askTutor({
        learner_id: learner.id,
        topic: targetTopic,
        question: asked,
        language: targetLang,
      });
      setTurns((prev) => [
        ...prev,
        {
          key: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          question: asked,
          response,
        },
      ]);
      if (!opts?.isRetry) setQuestion("");
      setLastFailed(null);
    } catch (err) {
      setError(toFriendlyError(err));
      setLastFailed({ text: asked, topic: targetTopic, language: targetLang });
    } finally {
      setAsking(false);
    }
  }

  const placeholder =
    INPUT_PLACEHOLDERS[language] ||
    `Ask a question about ${topic || "your topic"}…`;

  if (!learner) {
    return (
      <StepGate
        title="Create your learner profile first"
        description="The tutor needs your level, goal and weak topics before it can personalise an explanation."
        cta="Create profile"
        to="/profile"
      />
    );
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        variant="light"
        eyebrow="Step 4 of 5"
        title="AI tutor"
        description="Explanations are written for your level, framed around your goal, and weighted toward your weak topics."
        action={
          <Button
            variant="secondary"
            size="sm"
            onClick={() => navigate("/quiz")}
            icon={<ArrowRight className="h-3.5 w-3.5" />}
          >
            Skip to practice
          </Button>
        }
      />

      <Card>
        <CardHeader
          title="Ask about a topic"
          description="Pick a topic from your roadmap and your language, then ask anything in your own words."
        />
        <CardBody>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="tutor-topic"
                className="mb-1.5 block text-sm font-medium text-ink-800"
              >
                Topic
              </label>
              {topicOptions.length ? (
                <select
                  id="tutor-topic"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  className="h-11 w-full rounded-xl border border-ink-200 bg-white px-3.5 text-sm text-ink-900 shadow-sm transition focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
                >
                  {topicOptions.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  id="tutor-topic"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder={learner.topic}
                  className="h-11 w-full rounded-xl border border-ink-200 bg-white px-3.5 text-sm text-ink-900 shadow-sm transition focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
                />
              )}
            </div>

            <div>
              <label
                htmlFor="tutor-language"
                className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-ink-800"
              >
                <Globe className="h-3.5 w-3.5 text-brand-600" />
                Learning language
              </label>
              <select
                id="tutor-language"
                value={language}
                onChange={(e) => setLanguage(e.target.value as LanguageCode)}
                className="h-11 w-full rounded-xl border border-ink-200 bg-white px-3.5 text-sm text-ink-900 shadow-sm transition focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              >
                {LANGUAGE_OPTIONS.map((opt) => (
                  <option key={opt.code} value={opt.code}>
                    {opt.nativeName === opt.name
                      ? opt.name
                      : `${opt.nativeName} · ${opt.name}`}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <p className="mt-2.5 text-xs text-ink-500">
            {language === "en-IN"
              ? "Answered live by Sarvam with your progress context. Press Listen on any answer to hear it in Bulbul's voice."
              : `Answers are delivered in ${selectedLangOption.nativeName} (${selectedLangOption.name}) via Sarvam Mayura with English technical keywords and code preserved. Press Listen to hear them with Bulbul.`}
          </p>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {STARTER_QUESTIONS_BY_LANG[language].map((starter) => (
              <button
                key={starter}
                type="button"
                onClick={() => setQuestion(starter)}
                className="rounded-full bg-ink-50 px-3 py-1.5 text-xs font-medium text-ink-600 ring-1 ring-inset ring-ink-200 transition hover:bg-ink-100"
              >
                {starter}
              </button>
            ))}
          </div>

          <form
            className="mt-4 flex flex-col gap-2 sm:flex-row"
            onSubmit={(e) => {
              e.preventDefault();
              void send(question);
            }}
          >
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={placeholder}
              className="h-11 flex-1 rounded-xl border border-ink-200 bg-white px-3.5 text-sm text-ink-900 shadow-sm transition placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
              aria-label="Your question"
            />
            <Button
              type="submit"
              size="lg"
              loading={asking}
              disabled={!canAsk || !question.trim()}
              icon={<Send className="h-4 w-4" />}
            >
              Ask
            </Button>
          </form>
        </CardBody>
      </Card>

      {error ? (
        <div className="mt-4">
          <ErrorState
            message={error}
            className="py-6"
            onRetry={
              lastFailed
                ? () =>
                    void send(lastFailed.text, {
                      topicOverride: lastFailed.topic,
                      languageOverride: lastFailed.language,
                      isRetry: true,
                    })
                : undefined
            }
          />
          {lastFailed ? (
            <p className="mt-2 text-center text-xs text-ink-500">
              Retry will resend: “{lastFailed.text}” in{" "}
              {languageOptionFor(lastFailed.language).name} (topic: {lastFailed.topic}).
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="mt-5 space-y-5">
        {turns.map((turn) => (
          <div key={turn.key} className="space-y-2.5">
            <div className="flex items-start justify-end gap-2.5">
              <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-brand-600 px-4 py-2.5 text-sm text-white shadow-sm">
                {turn.question}
              </div>
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-ink-900 text-white">
                {learner.name.charAt(0).toUpperCase()}
              </span>
            </div>
            <TutorMessageCard response={turn.response} />
          </div>
        ))}

        {asking ? (
          <div className="flex items-center gap-2.5 rounded-2xl border border-ink-200 bg-white px-4 py-3.5 shadow-sm">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
              <Sparkles className="h-4 w-4 animate-pulse" />
            </span>
            <p className="text-sm text-ink-500">
              {askingLanguage === "en-IN"
                ? "Personalising an explanation with Sarvam for your level…"
                : `Writing your explanation and translating it to ${languageOptionFor(askingLanguage).name} with Mayura…`}
            </p>
          </div>
        ) : null}

        {!turns.length && !asking ? (
          <Card>
            <CardBody className="flex flex-col items-center gap-3 py-10 text-center">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
                <GraduationCap className="h-6 w-6" />
              </span>
              <div>
                <p className="font-medium text-ink-900">
                  Your personalised tutor session starts here
                </p>
                <p className="mx-auto mt-1 max-w-md text-sm text-ink-500">
                  Pick a topic and language above. The tutor uses your assessment
                  score, weak topics, roadmap position and recent quiz results to
                  shape the answer, and Bulbul can read it aloud.
                </p>
              </div>
            </CardBody>
          </Card>
        ) : null}

        <div ref={threadEnd} />
      </div>

      {turns.length ? (
        <div className="mt-6 flex flex-col items-center gap-2 rounded-2xl border border-dashed border-ink-300 bg-white px-6 py-6 text-center">
          <Wand2 className="h-5 w-5 text-brand-600" />
          <p className="text-sm font-medium text-ink-900">
            Ready to lock it in with practice questions?
          </p>
          <p className="mx-auto max-w-sm text-xs text-ink-500">
            The quiz difficulty adapts to your answers, so it will start at
            exactly the right level.
          </p>
          <Button
            className="mt-1"
            onClick={() => navigate("/quiz")}
            icon={<ArrowRight className="h-4 w-4" />}
          >
            Start adaptive quiz
          </Button>
        </div>
      ) : null}

      <div className="mt-6">
        <TutorHistory learnerId={learner.id} refreshKey={turns.length} />
      </div>
    </div>
  );
}
