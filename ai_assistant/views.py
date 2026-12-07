from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from google.genai.errors import ServerError

from .services import ask_gemini


def chat_page(request):
    return render(request, "ai_assistant/chat.html")




@require_POST
def chat_view(request):

    message = request.POST.get("message")

    if not message:
        return JsonResponse(
            {"error": "Message is required"},
            status=400
        )

    try:
        response = ask_gemini(message)

        return JsonResponse({
            "response": response
        })

    except ServerError:
        return JsonResponse({
            "error": "Gemini is  temporarily unavailable. Please try again."
        }, status=503)