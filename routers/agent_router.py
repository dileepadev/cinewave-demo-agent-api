from fastapi import APIRouter, HTTPException
from services.agent_service import (
    setup_project_client,
    get_or_create_agent_and_thread,
    send_user_message,
    process_run,
    display_latest_assistant_message,
)


from models.chat_response_model import ChatMessage, ChatHistory, UserChatRequest

router = APIRouter()


@router.post("/agent/chat", response_model=ChatHistory)
async def chat_with_agent(request: UserChatRequest):
    """
    POST endpoint to chat with the agent. Returns the agent's response and chat history.
    """
    try:
        user_message = request.user_message
        project_client, model_deployment_name = setup_project_client()
        agent_id = request.agent_id
        thread_id = request.thread_id
        agent, thread = get_or_create_agent_and_thread(
            project_client, model_deployment_name, agent_id, thread_id)
        send_user_message(project_client, thread, user_message)
        process_run(project_client, thread, agent)
        agent_response = display_latest_assistant_message(
            project_client, thread)
        chat_history = [
            ChatMessage(role="user", content=user_message),
            ChatMessage(role="assistant", content=agent_response or "")
        ]
        if agent is None:
            raise HTTPException(
                status_code=500, detail="Agent not found.")
        if thread is None:
            raise HTTPException(
                status_code=500, detail="Thread not found.")
        return ChatHistory(messages=chat_history, agent_id=agent['id'], thread_id=thread['id'])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
