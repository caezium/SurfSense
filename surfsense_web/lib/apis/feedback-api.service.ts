import {
	feedbackResponse,
	type SubmitFeedbackRequest,
	submitFeedbackRequest,
} from "@/contracts/types/feedback.types";
import { ValidationError } from "@/lib/error";
import { baseApiService } from "./base-api.service";

class FeedbackApiService {
	/**
	 * Submit (upsert) the current user's feedback for an assistant message.
	 * Idempotent on (message_id, user_id).
	 */
	submitFeedback = async (request: SubmitFeedbackRequest) => {
		const parsed = submitFeedbackRequest.safeParse(request);

		if (!parsed.success) {
			const errorMessage = parsed.error.issues.map((issue) => issue.message).join(", ");
			throw new ValidationError(`Invalid request: ${errorMessage}`);
		}

		return baseApiService.post("/api/v1/feedback", feedbackResponse, {
			body: {
				message_id: parsed.data.message_id,
				rating: parsed.data.rating,
				comment: parsed.data.comment ?? null,
			},
		});
	};
}

export const feedbackApiService = new FeedbackApiService();
