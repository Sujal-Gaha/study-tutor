import type { FinishReason, TopicReason } from '../api/types.ts'

export const REASON_LABELS: Record<TopicReason, string> = {
  new: 'New topic',
  review_due: 'Review due',
  reinforce: 'Needs another pass',
}

export const FINISH_MESSAGES: Record<FinishReason, string> = {
  learner_finished: 'Nice work. Your progress is saved, so pick up where you left off any time.',
  all_caught_up: "You've covered everything that's due. Reviews will show up on your dashboard.",
  session_limit: "That's a full session. Take a break and come back for the next topic.",
}
