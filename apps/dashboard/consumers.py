import json
import asyncio
from channels.generic.websocket import AsyncWebsocketConsumer

class DashboardConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.group_name = 'dashboard_logs'

        # Join room group
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.accept()
        
        # Start a background task to send performance metrics
        self.perf_task = asyncio.create_task(self.send_perf_metrics())

    async def disconnect(self, close_code):
        # Leave room group
        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name
        )
        if hasattr(self, 'perf_task'):
            self.perf_task.cancel()

    # Receive message from room group (from celery task)
    async def train_log(self, event):
        message = event['message']
        await self.send(text_data=json.dumps({
            'type': 'train_log',
            'message': message
        }))

    async def train_result(self, event):
        data = event['data']
        await self.send(text_data=json.dumps({
            'type': 'train_result',
            'data': data
        }))
        
    async def send_perf_metrics(self):
        while True:
            # Fake latency metric for now, could be real if integrated with some APM
            import random
            latency = random.randint(10, 50) + random.random() * 10
            
            await self.send(text_data=json.dumps({
                'type': 'perf_metric',
                'data': {
                    'latency': latency
                }
            }))
            await asyncio.sleep(1)
