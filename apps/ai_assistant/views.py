import json
import requests
from django.conf import settings
from django.shortcuts import render
from django.http import StreamingHttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404
from movies.models import Movie, Rating
from .models import ChatSession, ChatMessage
import uuid

@login_required
def chat_page(request):
    """渲染 AI 对话独立页面"""
    return render(request, 'ai_assistant/chat.html')

@login_required
@require_GET
def get_sessions(request):
    """获取用户的历史会话列表"""
    sessions = ChatSession.objects.filter(user=request.user).values('session_id', 'title', 'created_at')
    return JsonResponse({'sessions': list(sessions)})

@login_required
@require_GET
def get_session_messages(request, session_id):
    """获取指定会话的消息记录"""
    session = get_object_or_404(ChatSession, session_id=session_id, user=request.user)
    messages = session.messages.all().values('role', 'content', 'created_at')
    return JsonResponse({'messages': list(messages)})

@login_required
@require_POST
def delete_session(request, session_id):
    """删除指定的历史会话"""
    session = get_object_or_404(ChatSession, session_id=session_id, user=request.user)
    session.delete()
    return JsonResponse({'status': 'success'})

@login_required
@csrf_exempt
@require_POST
def chat_api(request):
    """
    处理用户与 AI 的对话请求 (流式响应 + 简单的 RAG 电影上下文注入 + 会话保存)
    """
    try:
        # Debug Log
        print(f"Received chat request: {request.body.decode('utf-8')}")
        
        data = json.loads(request.body)
        user_message = data.get('message', '').strip()
        history = data.get('history', []) 
        session_id = data.get('session_id') # 前端传入 session_id

        if not user_message:
            return JsonResponse({'error': '消息不能为空'}, status=400)

        # --- 0. 会话管理 (仅针对登录用户) ---
        current_session = None
        if request.user.is_authenticated and session_id:
            current_session, created = ChatSession.objects.get_or_create(
                session_id=session_id,
                user=request.user,
                defaults={'title': user_message[:20]} # 用第一句话做标题
            )
            # 保存用户消息
            ChatMessage.objects.create(session=current_session, role='user', content=user_message)

        # --- 1. 构建 RAG 上下文 (电影检索) ---
        # 简单提取关键词 (这里只是示例，实际上可以使用更复杂的 NLP)
        keywords = user_message[:20] # 取前20个字作为简单检索依据
        
        # 在数据库中查找相关高分电影 (Top 8)
        # 逻辑：标题包含关键词 OR 类型包含关键词，且评分较高
        relevant_movies = Movie.objects.filter(
            Q(title__icontains=keywords) | Q(genres__icontains=keywords)
        ).order_by('-avg_rating')[:8]

        # 如果没有找到，尝试找一些热门电影作为备选
        if not relevant_movies:
            relevant_movies = Movie.objects.order_by('-avg_rating')[:8]

        # 构建电影信息上下文 (JSON 格式传给 AI) 和 元数据 (传给前端)
        movie_context_text = ""
        movie_metadata = {}

        if relevant_movies:
            movie_context_text += "\n\n【数据库中可推荐的电影列表】(如果用户询问推荐，请优先从这里选择，并必须在电影名后加上 [MOVIE:ID] 标记)：\n"
            for m in relevant_movies:
                movie_context_text += f"- ID:{m.id} | 片名:《{m.title}》 | 类型:{m.genres} | 评分:{m.avg_rating}\n"
                
                # 准备传给前端的元数据 (包含海报)
                poster = m.poster_url if m.poster_url else "https://via.placeholder.com/300x450?text=No+Poster"
                if not poster.startswith('http'):
                     poster = f"https://image.tmdb.org/t/p/w500{poster}"
                
                movie_metadata[m.id] = {
                    'title': m.title,
                    'poster': poster,
                    'rating': m.avg_rating,
                    'year': m.release_date.year if m.release_date else 'N/A'
                }

        # --- 2. 构建系统提示词 (System Prompt) ---
        movie_count = len(relevant_movies) if relevant_movies else 0
        
        system_prompt = f"""你是一个专业的电影推荐助手 "MovieRec AI"。
你的风格幽默风趣，喜欢用 emoji。
你可以根据用户的描述推荐电影，也可以聊电影相关的八卦、影评。

【重要指令】：
1. 如果用户要求推荐电影，请推荐 {movie_count} 部电影（如果列表为空则告诉用户没找到）。这 {movie_count} 部电影必须完全来自下面的【数据库列表】。
2. 每部推荐的电影名后面必须紧跟 `[MOVIE:ID]` 标记。并且同一个 ID 只能出现一次！
   例如：推荐你看《星际穿越》[MOVIE:123]，非常经典。
3. 绝对不要推荐【数据库列表】中没有的电影，也不要自己编造电影！
4. 推荐理由要简短有力（50字以内）。
5. 请用中文回答。

{movie_context_text}"""

        # 获取用户画像 (如果已登录)
        user_profile = ""
        if request.user.is_authenticated:
            # 获取最近喜欢的电影
            recent_likes = Rating.objects.filter(user=request.user, score__gte=8).order_by('-created_at')[:5]
            if recent_likes:
                titles = [r.movie.title for r in recent_likes]
                user_profile = f"用户最近喜欢看过：{', '.join(titles)}。"
        
        if user_profile:
            system_prompt += f"\n\n关于当前用户的信息：{user_profile} 请结合这些信息进行个性化回答。"

        # --- 3. 构建消息列表 ---
        messages = [{'role': 'system', 'content': system_prompt}]
        
        # 添加历史上下文
        for turn in history[-3:]:
            if 'user' in turn:
                messages.append({'role': 'user', 'content': turn['user']})
            if 'ai' in turn:
                messages.append({'role': 'assistant', 'content': turn['ai']})
        
        messages.append({'role': 'user', 'content': user_message})

        # --- 4. 调用千问 API (流式) ---
        def event_stream():
            # [关键] 第一行先发送电影元数据，供前端渲染卡片使用
            yield f"data: {json.dumps({'meta': movie_metadata})}\n\n"
            
            # 如果没有配置 API Key，返回友好的提示
            if not getattr(settings, 'LLM_API_KEY', ''):
                import time
                warning_msg = "⚠️ **提示：未配置大模型 API Key**\n\nAI 助手目前处于离线模式。请在项目根目录的 `.env` 文件中配置 `LLM_API_KEY` (如阿里云百炼的通义千问 Key)，然后重启项目即可体验真实的 AI 推荐功能！🎬\n\n*(当前仅展示本地数据库影片元数据)*"
                for char in warning_msg:
                    yield f"data: {json.dumps({'content': char})}\n\n"
                    time.sleep(0.01)
                newline_data = json.dumps({'content': '\n'})
                yield f"data: {newline_data}\n\n"
                return

            # 模拟数据 (Mock) 开关 (已关闭)
            USE_MOCK = False

            if USE_MOCK:
                import time
                mock_responses = [
                    "好的，既然你喜欢科幻片，那我必须给你推荐这几部经典之作！🎬",
                    "首先是《星际穿越》[MOVIE:19995]，诺兰大神的烧脑神作，父爱穿越时空，哭死我了！😭",
                    "然后是《盗梦空间》[MOVIE:27205]，梦中梦的设定简直绝了。",
                    "如果你喜欢更硬核一点的，可以看看《火星救援》[MOVIE:286217]，种土豆救自己，非常励志！🥔",
                    "希望这些推荐你会喜欢！"
                ]
                
                # 如果数据库里有查到电影，尝试动态生成一点 Mock 数据
                if relevant_movies:
                     first_movie = relevant_movies[0]
                     mock_responses = [
                         f"根据你的口味，我觉得《{first_movie.title}》[MOVIE:{first_movie.id}] 非常适合你！",
                         f"它的类型是 {first_movie.genres}，评分高达 {first_movie.vote_average} 分。",
                         "快去看看吧！🍿"
                     ]

                for text in mock_responses:
                    # 模拟打字机效果，逐字发送
                    for char in text:
                        yield f"data: {json.dumps({'content': char})}\n\n"
                        time.sleep(0.02) # 控制打字速度
                    newline_json = json.dumps({'content': '\n'})
                    yield f"data: {newline_json}\n\n"
                return

            # 真实 API 调用 (原生 DashScope HTTP 接口)
            headers = {
                'Authorization': f'Bearer {settings.LLM_API_KEY}',
                'Content-Type': 'application/json',
                'X-DashScope-SSE': 'enable'  # 开启原生 SSE
            }
            
            # 转换 messages 格式 (如果是原生接口，通常不需要特别转换，但要注意结构)
            # 原生接口: { "model": "...", "input": { "messages": [...] }, "parameters": { ... } }
            payload = {
                'model': settings.LLM_MODEL,
                'input': {
                    'messages': messages
                },
                'parameters': {
                    'result_format': 'message',
                    'incremental_output': True  # 增量输出
                }
            }
            
            try:
                print(f"Sending request to DashScope API with payload: {json.dumps(payload, ensure_ascii=False)}")
                response = requests.post(
                    settings.LLM_API_URL, 
                    headers=headers, 
                    json=payload, 
                    stream=True
                )
                
                print(f"DashScope Response Status: {response.status_code}")
                if response.status_code != 200:
                    error_text = response.text
                    print(f"DashScope API Error: {error_text}")
                    yield f"data: {json.dumps({'error': f'API Error: {error_text}'})}\n\n"
                    return

                for line in response.iter_lines():
                    if line:
                        decoded_line = line.decode('utf-8')
                        print(f"Raw line: {decoded_line}") # DEBUG: Print raw line
                        
                        # 兼容 'data:' 和 'data: '
                        if decoded_line.startswith('data:'):
                            data_str = decoded_line[5:].strip()
                            # 原生接口可能不返回 [DONE]，而是依靠连接关闭
                            if not data_str or data_str == '[DONE]': continue
                            
                            try:
                                data_json = json.loads(data_str)
                                print(f"Parsed chunk: {data_json}") # DEBUG
                                
                                # 原生响应结构: {"output": {"text": "..."}}
                                if 'output' in data_json and 'text' in data_json['output']:
                                    content = data_json['output']['text']
                                    if content:
                                        # 注意：如果是 incremental_output=True，这里的 text 是增量，直接 yield
                                        yield f"data: {json.dumps({'content': content})}\n\n"
                                
                                # 或者有些模型返回 choices 结构
                                elif 'output' in data_json and 'choices' in data_json['output']:
                                    content = data_json['output']['choices'][0]['message'].get('content', '')
                                    if content:
                                        yield f"data: {json.dumps({'content': content})}\n\n"
                                
                                # 检查是否有错误信息
                                if 'code' in data_json and data_json['code']:
                                     yield f"data: {json.dumps({'error': data_json['message']})}\n\n"

                            except json.JSONDecodeError as e:
                                print(f"JSON Parse Error on chunk: {data_str}, error: {e}")
                                pass
            except Exception as e:
                print(f"Stream Error: {str(e)}")
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
            
            # --- 5. 保存 AI 回复到数据库 (会话管理) ---
            if current_session:
                # 累积完整的回复内容（这里简化处理，实际上应该把流式内容拼起来）
                # 由于这是生成器，我们很难在函数最后拿到完整内容，除非我们在 yield 的同时拼接
                # 但为了性能，通常我们在流式结束后再异步保存，或者在这里拼接
                pass 
                # 注意：Django StreamingHttpResponse 结束后，这个函数就退出了。
                # 更好的做法是：在上面的循环中拼接 full_response，然后在循环结束后保存。
        
        # 重新封装生成器以捕获完整回复
        def session_wrapper(stream_generator):
            full_response = ""
            for item in stream_generator:
                yield item
                # 尝试解析 item 中的 content
                try:
                    # item 格式: data: {"content": "..."}\n\n
                    if item.startswith("data: "):
                        data = json.loads(item[6:].strip())
                        if 'content' in data:
                            full_response += data['content']
                except:
                    pass
            
            # 流结束后保存
            if current_session and full_response:
                try:
                    ChatMessage.objects.create(session=current_session, role='ai', content=full_response)
                except Exception as e:
                    print(f"Failed to save AI message: {e}")

        return StreamingHttpResponse(session_wrapper(event_stream()), content_type='text/event-stream')

    except json.JSONDecodeError:
        print("JSON Decode Error")
        return JsonResponse({'error': '无效的 JSON 数据'}, status=400)
    except Exception as e:
        print(f"General Error: {str(e)}")
        return JsonResponse({'error': str(e)}, status=500)
