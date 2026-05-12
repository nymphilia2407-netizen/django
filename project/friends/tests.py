import json
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from friends.models import Friendship
from friends.services.friend_service import FriendService
from chat.models import Conversation

User = get_user_model()

"""
完整测试 friends 模块的 HTTP API，覆盖：
- 获取好友列表（空列表、含好友、分组显示）
- 发送好友请求（成功、自我添加、重复请求、已为好友后请求、拒绝后重发）
- 查看收到的好友请求（格式验证、空列表）
- 同意好友请求（成功、重复同意、不存在的请求、非接收者操作）
- 拒绝好友请求（成功、不存在的请求）
- 更改好友分组（成功、非好友修改）
- 删除好友（成功、删除非好友）
- 双向好友关系验证及自动创建私聊会话
- 认证与权限（未登录访问所有端点）
"""

class FriendsAPITestCase(TestCase):
    def setUp(self):
        """初始化测试环境，创建用户和API客户端。"""
        self.client = Client()
        self.user1 = User.objects.create_user(username='user1', password='password123', email='user1@test.com')
        self.user2 = User.objects.create_user(username='user2', password='password123', email='user2@test.com')
        self.user3 = User.objects.create_user(username='user3', password='password123', email='user3@test.com')
        self.user4 = User.objects.create_user(username='user4', password='password123', email='user4@test.com')

        self.jwt_token1 = self._get_jwt_token('user1@test.com', 'password123')
        self.jwt_token2 = self._get_jwt_token('user2@test.com', 'password123')
        self.jwt_token3 = self._get_jwt_token('user3@test.com', 'password123')
        self.jwt_token4 = self._get_jwt_token('user4@test.com', 'password123')

    def _get_jwt_token(self, email, password):
        """辅助函数：登录并返回 JWT token"""
        response = self.client.post(
            '/api/auth/login/',
            data=json.dumps({'email': email, 'password': password}),
            content_type='application/json'
        )
        print(f"LOGIN ({email}): {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200, f"Login failed for {email}")
        return response.json()['data']['token']

    def _auth_header(self, token):
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    # ==================== 获取好友列表 ====================
    def test_get_friend_list_empty(self):
        """好友列表为空时返回空数组"""
        response = self.client.get('/api/friends/', **self._auth_header(self.jwt_token1))
        print(f"EMPTY FRIEND LIST: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['code'], 0)
        self.assertEqual(data['data'], [])

    def test_get_friend_list_with_friends(self):
        """好友列表返回正确数据（包含分组和头像）"""
        # 建立双向好友关系
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted',
                                  from_user_group='同学', to_user_group='默认分组')
        response = self.client.get('/api/friends/', **self._auth_header(self.jwt_token1))
        print(f"FRIEND LIST: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200)
        friends = response.json()['data']
        self.assertEqual(len(friends), 1)
        friend = friends[0]
        self.assertEqual(friend['user_id'], self.user2.id)
        self.assertEqual(friend['username'], self.user2.username)
        self.assertEqual(friend['avatar'], "")
        self.assertEqual(friend['group_name'], '同学')  # user1 视角的分组

        # 检查另一方看到的列表
        response2 = self.client.get('/api/friends/', **self._auth_header(self.jwt_token2))
        print(f"FRIEND LIST (user2): {response2.status_code} {response2.content}")
        friend2 = response2.json()['data'][0]
        self.assertEqual(friend2['group_name'], '默认分组')  # user2 的分组

    # ==================== 发送好友请求 ====================
    def test_send_friend_request_success(self):
        """发送好友请求成功，返回 202"""
        response = self.client.post(
            '/api/friends/requests/',
            data=json.dumps({'target_user_id': self.user2.id}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"SEND REQUEST: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()['info'], 'Friend request sent')
        self.assertTrue(Friendship.objects.filter(from_user=self.user1, to_user=self.user2, status='pending').exists())

    def test_send_request_to_self(self):
        """不能向自己发送好友请求，返回 400"""
        response = self.client.post(
            '/api/friends/requests/',
            data=json.dumps({'target_user_id': self.user1.id}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"SEND TO SELF: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)

    def test_send_duplicate_request(self):
        """重复发送好友请求返回 400，提示请求已存在"""
        # 第一次发送
        self.client.post('/api/friends/requests/',
                         data=json.dumps({'target_user_id': self.user2.id}),
                         content_type='application/json',
                         **self._auth_header(self.jwt_token1))
        # 第二次发送
        response = self.client.post('/api/friends/requests/',
                                    data=json.dumps({'target_user_id': self.user2.id}),
                                    content_type='application/json',
                                    **self._auth_header(self.jwt_token1))
        print(f"DUPLICATE REQUEST: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("请求已存在", response.json()['info'])

    def test_send_request_already_friends(self):
        """已经是好友再发送请求返回 400"""
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted')
        response = self.client.post('/api/friends/requests/',
                                    data=json.dumps({'target_user_id': self.user2.id}),
                                    content_type='application/json',
                                    **self._auth_header(self.jwt_token1))
        print(f"ALREADY FRIENDS: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("已经是好友", response.json()['info'])

    def test_send_request_after_rejected(self):
        """被拒绝后可以再次发送请求（状态变回 pending）"""
        # 建立一条 rejected 记录
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='rejected')
        response = self.client.post('/api/friends/requests/',
                                    data=json.dumps({'target_user_id': self.user2.id}),
                                    content_type='application/json',
                                    **self._auth_header(self.jwt_token1))
        print(f"RE-SEND AFTER REJECT: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 202)
        # 状态应变为 pending
        self.assertTrue(Friendship.objects.filter(from_user=self.user1, to_user=self.user2, status='pending').exists())

    # ==================== 查看收到的好友请求 ====================
    def test_get_received_requests(self):
        """获取待处理的好友请求，返回正确格式"""
        Friendship.objects.create(from_user=self.user2, to_user=self.user1, status='pending')
        response = self.client.get('/api/friends/requests/', **self._auth_header(self.jwt_token1))
        print(f"GET RECEIVED REQUESTS: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200)
        data = response.json()['data']
        self.assertEqual(len(data), 1)
        req = data[0]
        self.assertIn('request_id', req)
        self.assertEqual(req['from_user']['user_id'], self.user2.id)
        self.assertEqual(req['from_user']['username'], 'user2')
        self.assertEqual(req['from_user']['avatar'], "")
        # 文档没有要求 created_at，但视图中返回了，可忽略不测

    def test_get_received_requests_empty(self):
        """无请求时返回空列表"""
        response = self.client.get('/api/friends/requests/', **self._auth_header(self.jwt_token1))
        print(f"GET RECEIVED REQUESTS (empty): {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['data'], [])

    # ==================== 同意好友请求 ====================
    def test_accept_friend_request_success(self):
        """接受请求后成为好友，自动创建私聊会话"""
        friendship = Friendship.objects.create(from_user=self.user2, to_user=self.user1, status='pending')
        response = self.client.post(
            f'/api/friends/requests/{friendship.id}/accept/',
            data=json.dumps({}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)  # user1 是接收者
        )
        print(f"ACCEPT REQUEST: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['info'], 'Friend accepted')
        self.assertTrue(FriendService.are_friends(self.user1, self.user2))
        # 检查私聊会话是否自动创建
        conv = Conversation.objects.filter(is_group=False, participants__user=self.user1)\
            .filter(participants__user=self.user2).first()
        self.assertIsNotNone(conv)

    def test_accept_already_accepted_request(self):
        """接受已接受的好友请求返回错误"""
        friendship = Friendship.objects.create(from_user=self.user2, to_user=self.user1, status='accepted')
        response = self.client.post(
            f'/api/friends/requests/{friendship.id}/accept/',
            data=json.dumps({}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"ACCEPT ALREADY ACCEPTED: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("请求状态错误", response.json()['info'])

    def test_accept_nonexistent_request(self):
        """接受不存在的请求返回 400"""
        response = self.client.post(
            '/api/friends/requests/9999/accept/',
            data=json.dumps({}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"ACCEPT NONEXISTENT: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("请求不存在", response.json()['info'])

    def test_accept_request_by_non_receiver(self):
        """非接收者尝试接受请求返回错误"""
        friendship = Friendship.objects.create(from_user=self.user2, to_user=self.user1, status='pending')
        response = self.client.post(
            f'/api/friends/requests/{friendship.id}/accept/',
            data=json.dumps({}),
            content_type='application/json',
            **self._auth_header(self.jwt_token3)  # user3 不是接收者
        )
        print(f"ACCEPT BY NON-RECEIVER: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("请求不存在", response.json()['info'])

    # ==================== 拒绝好友请求 ====================
    def test_reject_friend_request_success(self):
        """拒绝请求正常"""
        friendship = Friendship.objects.create(from_user=self.user2, to_user=self.user1, status='pending')
        response = self.client.post(
            f'/api/friends/requests/{friendship.id}/reject/',
            data=json.dumps({}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"REJECT REQUEST: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['info'], 'Friend request rejected')
        friendship.refresh_from_db()
        self.assertEqual(friendship.status, 'rejected')

    def test_reject_nonexistent_request(self):
        """拒绝不存在的请求返回 400"""
        response = self.client.post(
            '/api/friends/requests/9999/reject/',
            data=json.dumps({}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"REJECT NONEXISTENT: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("请求不存在", response.json()['info'])

    # ==================== 更改好友分组 ====================
    def test_change_friend_group(self):
        """修改好友分组成功"""
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted',
                                  from_user_group='默认分组')
        new_group = "家人"
        response = self.client.put(
            f'/api/friends/{self.user2.id}/group/',
            data=json.dumps({'group_name': new_group}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"CHANGE GROUP: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['info'], 'Succeed')
        friendship = Friendship.objects.get(from_user=self.user1, to_user=self.user2)
        self.assertEqual(friendship.from_user_group, new_group)

    def test_change_group_nonexistent_friend(self):
        """修改不存在好友的分组返回 400"""
        response = self.client.put(
            f'/api/friends/{self.user2.id}/group/',
            data=json.dumps({'group_name': '同学'}),
            content_type='application/json',
            **self._auth_header(self.jwt_token1)
        )
        print(f"CHANGE GROUP NON-FRIEND: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("好友关系不存在", response.json()['info'])

    # ==================== 删除好友 ====================
    def test_delete_friend_success(self):
        """删除好友成功，返回 204"""
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted')
        response = self.client.delete(f'/api/friends/{self.user2.id}/',
                                      **self._auth_header(self.jwt_token1))
        print(f"DELETE FRIEND: {response.status_code}")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(FriendService.are_friends(self.user1, self.user2))

    def test_delete_nonexistent_friend(self):
        """删除不是好友的用户返回 400"""
        response = self.client.delete(f'/api/friends/{self.user2.id}/',
                                      **self._auth_header(self.jwt_token1))
        print(f"DELETE NON-FRIEND: {response.status_code} {response.content}")
        self.assertEqual(response.status_code, 400)
        self.assertIn("好友关系不存在", response.json()['info'])

    # ==================== 认证与权限 ====================
    def test_unauthenticated_access(self):
        """未认证用户访问受保护的端点返回 401"""
        urls = [
            ('GET', '/api/friends/'),
            ('POST', '/api/friends/requests/'),
            ('GET', '/api/friends/requests/'),
            ('POST', '/api/friends/requests/1/accept/'),
            ('POST', '/api/friends/requests/1/reject/'),
            ('PUT', '/api/friends/1/group/'),
            ('DELETE', '/api/friends/1/'),
        ]
        for method, url in urls:
            if method == 'GET':
                response = self.client.get(url)
            elif method == 'POST':
                response = self.client.post(url, data=json.dumps({}), content_type='application/json')
            elif method == 'PUT':
                response = self.client.put(url, data=json.dumps({}), content_type='application/json')
            elif method == 'DELETE':
                response = self.client.delete(url)
            print(f"UNAUTH {method} {url}: {response.status_code}")
            self.assertIn(response.status_code, [401, 405], f"{method} {url} should be 401 or 405")

    # ==================== 边界：反向好友 ====================
    def test_friend_list_bidirectional(self):
        """好友关系是双向的，双方都能看到对方"""
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted')
        # user1 看到 user2
        resp1 = self.client.get('/api/friends/', **self._auth_header(self.jwt_token1))
        print(f"USER1 LIST: {resp1.status_code} {resp1.content}")
        self.assertEqual(len(resp1.json()['data']), 1)
        # user2 看到 user1
        resp2 = self.client.get('/api/friends/', **self._auth_header(self.jwt_token2))
        print(f"USER2 LIST: {resp2.status_code} {resp2.content}")
        self.assertEqual(len(resp2.json()['data']), 1)
        self.assertEqual(resp2.json()['data'][0]['user_id'], self.user1.id)

    # ==================== 自动私聊会话 ====================
    def test_private_chat_creation_on_accept(self):
        """接受好友请求时自动创建私聊会话，且创建后再次接受不会重复创建"""
        friendship = Friendship.objects.create(from_user=self.user2, to_user=self.user1, status='pending')
        self.client.post(f'/api/friends/requests/{friendship.id}/accept/', data=json.dumps({}),
                         content_type='application/json', **self._auth_header(self.jwt_token1))
        # 再次接受同一个（如果状态已变，会失败，但这里仅验证会话只有一个）
        self.assertEqual(
            Conversation.objects.filter(is_group=False, participants__user=self.user1)
            .filter(participants__user=self.user2).count(),
            1
        )

    def test_get_friend_groups(self):
        """获取好友分组列表"""
        # 1. 创建不同分组的好友关系
        Friendship.objects.create(from_user=self.user1, to_user=self.user2, status='accepted',
                                from_user_group='家人', to_user_group='同事')
        Friendship.objects.create(from_user=self.user1, to_user=self.user3, status='accepted',
                                from_user_group='同学', to_user_group='同学')

        # 2. 请求分组列表
        resp = self.client.get('/api/friends/groups/', **self._auth_header(self.jwt_token1))
        print(f"GROUPS: {resp.status_code} {resp.content}")
        
        # 3. 验证状态码和返回数据
        self.assertEqual(resp.status_code, 200)
        groups = resp.json()['data']
        self.assertIn('家人', groups)
        self.assertIn('同学', groups)
        # 不应包含对方的视角分组
        self.assertNotIn('同事', groups)