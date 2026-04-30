import json
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from friends.models import Friendship
from friends.services.friend_service import FriendService
from chat.models import Conversation

User = get_user_model()

class FriendsAPITestCase(TestCase):
    def setUp(self):
        """初始化测试环境，创建用户和API客户端。"""
        self.client = Client()
        self.user1 = User.objects.create_user(username='user1', password='password123', email='user1@test.com')
        self.user2 = User.objects.create_user(username='user2', password='password123', email='user2@test.com')
        self.user3 = User.objects.create_user(username='user3', password='password123', email='user3@test.com')

        self.jwt_token1 = self._get_jwt_token('user1@test.com', 'password123')
        self.jwt_token2 = self._get_jwt_token('user2@test.com', 'password123')
        self.jwt_token3 = self._get_jwt_token('user3@test.com', 'password123')

    def _get_jwt_token(self, email, password):
        """辅助函数，用于登录并获取JWT令牌。"""
        response = self.client.post(
            '/api/auth/login/',
            data=json.dumps({'email': email, 'password': password}),
            content_type='application/json'
        )
        print("LOGIN:", response.status_code, response.content)
        self.assertEqual(response.status_code, 200, f"Login failed for {email}, cannot retrieve JWT token for tests.")
        return response.json()['data']['token']

    def _get_auth_header(self, token):
        """返回认证头字典。"""
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    def test_friend_request_workflow_and_private_chat_creation(self):
        """测试完整的好友请求工作流，并验证私聊会话是否自动创建。"""
        # 1. user1 向 user2 发送好友请求
        response = self.client.post(
            '/api/friends/requests/',
            data=json.dumps({'target_user_id': self.user2.id}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token1)
        )
        print("SEND REQUEST:", response.status_code, response.json())
        self.assertEqual(response.status_code, 202)  # 需求文档要求 202 Accepted
        self.assertEqual(response.json()['info'], 'Friend request sent')

        self.assertTrue(Friendship.objects.filter(from_user=self.user1, to_user=self.user2, status='pending').exists())

        # 2. user2 查看收到的好友请求
        response = self.client.get('/api/friends/requests/', **self._get_auth_header(self.jwt_token2))
        print("GET REQUESTS:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        request_data = response.json()['data'][0]
        request_id = request_data['request_id']

        # 3. user2 接受好友请求
        response = self.client.post(
            f'/api/friends/requests/{request_id}/accept/',
            data=json.dumps({}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token2)
        )
        print("ACCEPT:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['info'], 'Friend accepted')

        self.assertTrue(FriendService.are_friends(self.user1, self.user2))
        # 验证私聊会话已自动创建（修复：使用 participants__user 跨关系查询）
        self.assertTrue(
            Conversation.objects.filter(is_group=False, participants__user=self.user1)
            .filter(participants__user=self.user2)
            .exists()
        )

        # 4. user1 向 user3 发送请求，user3 拒绝
        response_tmp = self.client.post(
            '/api/friends/requests/',
            data=json.dumps({'target_user_id': self.user3.id}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token1)
        )
        print("SEND REQUEST TO USER3:", response_tmp.status_code, response_tmp.json())

        requests_response = self.client.get('/api/friends/requests/', **self._get_auth_header(self.jwt_token3))
        print("USER3 RECEIVED:", requests_response.status_code, requests_response.json())
        request_id_to_reject = requests_response.json()['data'][0]['request_id']

        response = self.client.post(
            f'/api/friends/requests/{request_id_to_reject}/reject/',
            data=json.dumps({}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token3)
        )
        print("REJECT:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['info'], 'Friend request rejected')

        self.assertFalse(FriendService.are_friends(self.user1, self.user3))

    def test_get_friend_list(self):
        """测试获取好友列表。"""
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted')
        response = self.client.get('/api/friends/', **self._get_auth_header(self.jwt_token1))
        print("FRIEND LIST:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()['data']), 1)

    def test_change_friend_group(self):
        """测试修改好友分组。"""
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted')
        new_group_name = "Test Group"
        response = self.client.put(
            f'/api/friends/{self.user2.id}/group/',
            data=json.dumps({'group_name': new_group_name}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token1)
        )
        print("CHANGE GROUP:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        friendship = Friendship.objects.get(from_user=self.user1, to_user=self.user2)
        self.assertEqual(friendship.from_user_group, new_group_name)

    def test_delete_friend(self):
        """测试删除好友。"""
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted')
        response = self.client.delete(f'/api/friends/{self.user2.id}/', **self._get_auth_header(self.jwt_token1))
        print("DELETE:", response.status_code)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(FriendService.are_friends(self.user1, self.user2))

    def test_send_request_to_self(self):
        """测试不能向自己发送好友请求。"""
        response = self.client.post(
            '/api/friends/requests/',
            data=json.dumps({'target_user_id': self.user1.id}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token1)
        )
        print("SEND TO SELF:", response.status_code, response.json())
        self.assertEqual(response.status_code, 400)

    def test_send_duplicate_request(self):
        """测试不能重复发送好友请求。"""
        response1 = self.client.post(
            '/api/friends/requests/',
            data=json.dumps({'target_user_id': self.user2.id}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token1)
        )
        print("FIRST REQUEST:", response1.status_code, response1.json())
        self.assertEqual(response1.status_code, 202)  # 第一次发送成功，应为 202

        response = self.client.post(
            '/api/friends/requests/',
            data=json.dumps({'target_user_id': self.user2.id}),
            content_type='application/json',
            **self._get_auth_header(self.jwt_token1)
        )
        print("DUPLICATE REQUEST:", response.status_code, response.json())
        self.assertEqual(response.status_code, 400)
        self.assertIn("请求已存在", response.json()['info'])

    def test_unauthenticated_access(self):
        """测试未认证用户访问受保护的端点。"""
        response = self.client.get('/api/friends/')
        print("UNAUTH:", response.status_code)
        self.assertEqual(response.status_code, 401)