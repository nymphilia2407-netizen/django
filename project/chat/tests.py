import json
from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from friends.models import Friendship
from chat.models import Conversation, ConversationParticipant, Message, GroupAnnouncement

User = get_user_model()


class ChatAPITestCase(TestCase):
    """
    测试 chat 模块的 HTTP API 接口
    覆盖会话列表、设置、历史消息、群聊创建、成员管理、公告等功能。
    """

    def setUp(self):
        """初始化测试环境：创建用户、建立好友关系、准备会话和消息"""
        self.client = Client()

        # 创建三个测试用户
        self.user1 = User.objects.create_user(
            username='alice', password='password123', email='alice@test.com'
        )
        self.user2 = User.objects.create_user(
            username='bob', password='password123', email='bob@test.com'
        )
        self.user3 = User.objects.create_user(
            username='carol', password='password123', email='carol@test.com'
        )

        # 获取各自的 JWT token（通过登录 API）
        self.token1 = self._get_jwt_token('alice@test.com', 'password123')
        self.token2 = self._get_jwt_token('bob@test.com', 'password123')
        self.token3 = self._get_jwt_token('carol@test.com', 'password123')

        # 建立好友关系：alice 与 bob、alice 与 carol 均为好友
        Friendship.objects.create(
            from_user=self.user1, to_user=self.user2, status='accepted'
        )
        Friendship.objects.create(
            from_user=self.user1, to_user=self.user3, status='accepted'
        )

        # 手动创建 alice 和 bob 的私聊会话（模拟接受好友请求后自动创建）
        self.private_conv = Conversation.objects.create(is_group=False)
        ConversationParticipant.objects.create(
            conversation=self.private_conv, user=self.user1
        )
        ConversationParticipant.objects.create(
            conversation=self.private_conv, user=self.user2
        )

        # 为私聊添加几条测试消息
        self.msg1 = Message.objects.create(
            conversation=self.private_conv,
            sender=self.user1,
            content='Hello Bob'
        )
        self.msg2 = Message.objects.create(
            conversation=self.private_conv,
            sender=self.user2,
            content='Hi Alice',
            reply_to=self.msg1  # 回复第一条消息
        )
        # 更新第一条消息的回复计数
        self.msg1.reply_count = 1
        self.msg1.save()

        # 设置 alice 的已读位置（用于测试未读数）
        participant = ConversationParticipant.objects.get(
            conversation=self.private_conv, user=self.user1
        )
        participant.last_read_message_id = self.msg1.id  # 只读了第一条
        participant.save()

    def _get_jwt_token(self, email, password):
        """辅助方法：登录并返回 JWT token"""
        response = self.client.post(
            '/api/auth/login/',
            data=json.dumps({'email': email, 'password': password}),
            content_type='application/json'
        )
        print("LOGIN:", response.status_code, response.content)
        self.assertEqual(response.status_code, 200,
                         f"Login failed for {email}, cannot retrieve JWT token for tests.")
        return response.json()['data']['token']

    def _auth_header(self, token):
        """构建 Authorization 头"""
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    # ========== 会话列表 ==========
    def test_get_conversation_list(self):
        """测试获取会话列表，验证返回结构、未读数、最后消息"""
        response = self.client.get(
            '/api/chat/conversations', **self._auth_header(self.token1)
        )
        print("GET CONVERSATION LIST:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['code'], 0)

        # 应该有两个会话：一个私聊和一个后续创建的群聊（本测试中只有一个私聊）
        self.assertGreaterEqual(len(data['data']), 1)

        # 检查私聊会话的结构
        private_conv = None
        for conv in data['data']:
            if conv['conversation_id'] == self.private_conv.id:
                private_conv = conv
                break
        self.assertIsNotNone(private_conv)
        self.assertEqual(private_conv['type'], 'private')
        self.assertEqual(private_conv['name'], 'bob')  # 对方用户名
        self.assertEqual(private_conv['is_pinned'], False)
        self.assertEqual(private_conv['is_muted'], False)
        # 未读数：消息总数2，已读到id=msg1，因此未读数为1（msg2）
        self.assertEqual(private_conv['unread_count'], 1)
        # 最后一条消息内容
        self.assertIsNotNone(private_conv['last_message'])
        self.assertEqual(private_conv['last_message']['content'], 'Hi Alice')
        print("会话列表验证通过：类型=%s，对方名称=%s，未读数=%d，最后消息=%s" %
              (private_conv['type'], private_conv['name'], private_conv['unread_count'],
               private_conv['last_message']['content']))

    # ========== 会话设置 ==========
    def test_update_conversation_settings(self):
        """测试修改会话的置顶和免打扰状态"""
        response = self.client.put(
            f'/api/chat/conversations/{self.private_conv.id}/settings',
            data=json.dumps({'is_pinned': True, 'is_muted': True}),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("UPDATE SETTINGS:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['code'], 0)

        # 验证数据库已更新
        participant = ConversationParticipant.objects.get(
            conversation=self.private_conv, user=self.user1
        )
        self.assertTrue(participant.is_pinned)
        self.assertTrue(participant.is_muted)
        print("设置更新成功：is_pinned=%s, is_muted=%s" % (participant.is_pinned, participant.is_muted))

    # ========== 聊天记录 ==========
    def test_get_messages(self):
        """测试获取历史聊天记录"""
        response = self.client.get(
            f'/api/chat/conversations/{self.private_conv.id}/messages',
            **self._auth_header(self.token1)
        )
        print("GET MESSAGES:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['code'], 0)
        messages = data['data']['messages']
        self.assertEqual(len(messages), 2)

        # 按时间降序排列，第一条应该是最新的消息
        self.assertEqual(messages[0]['content'], 'Hi Alice')
        self.assertEqual(messages[0]['sender']['username'], 'bob')
        self.assertEqual(messages[0]['reply_to'], self.msg1.id)
        self.assertEqual(messages[0]['reply_count'], 0)
        print("消息数=%d，首条消息内容=%s，reply_to=%s" %
              (len(messages), messages[0]['content'], messages[0]['reply_to']))

    def test_delete_messages(self):
        """测试删除聊天记录（逻辑删除，返回 204）"""
        response = self.client.delete(
            f'/api/chat/conversations/{self.private_conv.id}/messages',
            **self._auth_header(self.token1)
        )
        print("DELETE MESSAGES:", response.status_code)
        self.assertEqual(response.status_code, 204)

    # ========== 群聊创建 ==========
    def test_create_group_success(self):
        """测试从好友列表创建群聊，验证返回和数据库"""
        response = self.client.post(
            '/api/chat/groups',
            data=json.dumps({
                'group_name': 'Test Group',
                'member_ids': [self.user2.id]
            }),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("CREATE GROUP:", response.status_code, response.json())
        self.assertEqual(response.status_code, 201)
        resp_data = response.json()
        self.assertEqual(resp_data['code'], 0)
        self.assertEqual(resp_data['info'], 'Group created')
        group_id = resp_data['data']['conversation_id']
        self.assertIsNotNone(group_id)

        # 验证数据库
        group_conv = Conversation.objects.get(id=group_id, is_group=True)
        self.assertEqual(group_conv.name, 'Test Group')
        # 参与者：群主 alice + 成员 bob
        participants = group_conv.participants.all()
        self.assertEqual(participants.count(), 2)
        alice_part = participants.get(user=self.user1)
        self.assertEqual(alice_part.role, 'owner')
        bob_part = participants.get(user=self.user2)
        self.assertEqual(bob_part.role, 'member')
        print("群聊创建成功：名称=%s，成员数=%d" % (group_conv.name, participants.count()))

    def test_create_group_without_friendship(self):
        """测试与非好友创建群聊应失败（权限不足或参数错误）"""
        # 创建新用户 dave，与 alice 不是好友
        dave = User.objects.create_user(
            username='dave', password='password', email='dave@test.com'
        )
        response = self.client.post(
            '/api/chat/groups',
            data=json.dumps({
                'group_name': 'Fail Group',
                'member_ids': [dave.id]
            }),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("CREATE GROUP WITH NON-FRIEND:", response.status_code, response.json())
        # 应返回 400 错误，提示不是好友
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['info'], f"User {dave.id} is not your friend.")

    # ========== 群详情 ==========
    def test_get_group_detail(self):
        """测试获取群详细信息，包括成员和公告"""
        # 先创建一个群
        group = Conversation.objects.create(is_group=True, name='Detail Group')
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='owner')
        ConversationParticipant.objects.create(conversation=group, user=self.user2, role='member')
        # 发一条公告
        GroupAnnouncement.objects.create(
            conversation=group, author=self.user1, content='Welcome!'
        )

        response = self.client.get(
            f'/api/chat/groups/{group.id}',
            **self._auth_header(self.token1)
        )
        print("GET GROUP DETAIL:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['code'], 0)
        group_data = data['data']
        self.assertEqual(group_data['group_name'], 'Detail Group')
        self.assertEqual(len(group_data['members']), 2)
        # 验证成员角色
        members = {m['username']: m['role'] for m in group_data['members']}
        self.assertEqual(members.get('alice'), 'owner')
        self.assertEqual(members.get('bob'), 'member')
        # 公告
        self.assertEqual(len(group_data['announcements']), 1)
        self.assertEqual(group_data['announcements'][0]['content'], 'Welcome!')
        print("群详情验证通过：名称=%s，成员数=%d，公告数=%d" %
              (group_data['group_name'], len(group_data['members']), len(group_data['announcements'])))

    # ========== 邀请成员 ==========
    def test_invite_members_to_group(self):
        """测试群主邀请好友入群"""
        # 创建群，只有 alice 一个人
        group = Conversation.objects.create(is_group=True, name='Solo Group')
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='owner')

        # alice 邀请 bob 入群
        response = self.client.post(
            f'/api/chat/groups/{group.id}/members',
            data=json.dumps({'user_ids': [self.user2.id]}),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("INVITE MEMBERS:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['code'], 0)
        # 验证 bob 成为成员
        self.assertTrue(
            ConversationParticipant.objects.filter(
                conversation=group, user=self.user2, role='member'
            ).exists()
        )
        print("邀请成功：%s 已加入群聊" % self.user2.username)

    # ========== 移除成员 ==========
    def test_remove_member(self):
        """测试群主/管理员移除普通成员"""
        group = Conversation.objects.create(is_group=True, name='Remove Test')
        # alice 是 owner，bob 是 member
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='owner')
        ConversationParticipant.objects.create(conversation=group, user=self.user2, role='member')

        # owner 移除 bob
        response = self.client.delete(
            f'/api/chat/groups/{group.id}/members',
            data=json.dumps({'user_id': self.user2.id}),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("REMOVE MEMBER:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            ConversationParticipant.objects.filter(
                conversation=group, user=self.user2
            ).exists()
        )
        print("移除成功：%s 已不在群聊中" % self.user2.username)

    # ========== 权限变更 ==========
    def test_change_role(self):
        """测试群主设置管理员和转让群主"""
        group = Conversation.objects.create(is_group=True, name='Role Test')
        owner_part = ConversationParticipant.objects.create(
            conversation=group, user=self.user1, role='owner'
        )
        member_part = ConversationParticipant.objects.create(
            conversation=group, user=self.user2, role='member'
        )

        # 将 bob 提升为管理员
        response = self.client.put(
            f'/api/chat/groups/{group.id}/members',
            data=json.dumps({'user_id': self.user2.id, 'role': 'admin'}),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("SET ADMIN:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        member_part.refresh_from_db()
        self.assertEqual(member_part.role, 'admin')
        print("提升成功：%s 当前角色=%s" % (self.user2.username, member_part.role))

        # 转让群主给 bob
        response = self.client.put(
            f'/api/chat/groups/{group.id}/members',
            data=json.dumps({'user_id': self.user2.id, 'role': 'owner'}),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("TRANSFER OWNER:", response.status_code, response.json())
        self.assertEqual(response.status_code, 200)
        member_part.refresh_from_db()
        self.assertEqual(member_part.role, 'owner')
        owner_part.refresh_from_db()
        self.assertEqual(owner_part.role, 'member')  # 原群主降为普通成员
        print("转让成功：%s 成为群主，%s 降为成员" % (self.user2.username, self.user1.username))

    # ========== 退出群聊 ==========
    def test_quit_group(self):
        """测试普通成员退出群聊"""
        group = Conversation.objects.create(is_group=True, name='Quit Test')
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='member')
        ConversationParticipant.objects.create(conversation=group, user=self.user2, role='owner')

        # user1 退出
        response = self.client.delete(
            f'/api/chat/groups/{group.id}/members/me',
            **self._auth_header(self.token1)
        )
        print("QUIT GROUP:", response.status_code)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            ConversationParticipant.objects.filter(
                conversation=group, user=self.user1
            ).exists()
        )
        print("退出成功：%s 已不在群聊中" % self.user1.username)

    def test_owner_quit_restriction(self):
        """测试群主在有其他成员时不能直接退出"""
        group = Conversation.objects.create(is_group=True, name='Owner Quit')
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='owner')
        ConversationParticipant.objects.create(conversation=group, user=self.user2, role='member')

        response = self.client.delete(
            f'/api/chat/groups/{group.id}/members/me',
            **self._auth_header(self.token1)
        )
        print("OWNER QUIT RESTRICTION:", response.status_code, response.json())
        self.assertEqual(response.status_code, 400)
        self.assertIn('transfer ownership', response.json()['info'])

    # ========== 群公告 ==========
    def test_post_announcement(self):
        """测试群主/管理员发布公告"""
        group = Conversation.objects.create(is_group=True, name='Announce Test')
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='owner')

        response = self.client.post(
            f'/api/chat/groups/{group.id}/announcements',
            data=json.dumps({'content': 'Server maintenance tonight'}),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("POST ANNOUNCEMENT:", response.status_code, response.json())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['info'], 'Announcement published')
        self.assertTrue(
            GroupAnnouncement.objects.filter(
                conversation=group, content='Server maintenance tonight'
            ).exists()
        )
        print("公告发布成功")

    def test_announcement_permission_denied(self):
        """测试普通成员无法发布公告"""
        group = Conversation.objects.create(is_group=True, name='No Perm')
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='member')

        response = self.client.post(
            f'/api/chat/groups/{group.id}/announcements',
            data=json.dumps({'content': 'Should fail'}),
            content_type='application/json',
            **self._auth_header(self.token1)
        )
        print("ANNOUNCEMENT PERMISSION DENIED:", response.status_code, response.json())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['code'], 3)

    # ========== 权限与认证 ==========
    def test_unauthenticated_access(self):
        """测试未认证用户访问受保护接口应返回 401"""
        urls = [
            '/api/chat/conversations',
            '/api/chat/conversations/1/settings',
            '/api/chat/conversations/1/messages',
            '/api/chat/groups',
            '/api/chat/groups/1',
            '/api/chat/groups/1/members',
            '/api/chat/groups/1/members/me',
            '/api/chat/groups/1/announcements',
        ]
        for url in urls:
            response = self.client.get(url)
            print("UNAUTH ACCESS %s:" % url, response.status_code)
            # 统一检查状态码为 401 或 405（方法不允许）
            self.assertIn(response.status_code, [401, 405],
                          f"Unexpected status code for {url}: {response.status_code}")

    def test_non_member_cannot_access_group(self):
        """测试非群成员访问群详情或操作应被拒绝"""
        # 创建一个群，只有 user1 是成员
        group = Conversation.objects.create(is_group=True, name='Secret')
        ConversationParticipant.objects.create(conversation=group, user=self.user1, role='owner')

        # user2 不是成员，尝试获取详情
        response = self.client.get(
            f'/api/chat/groups/{group.id}',
            **self._auth_header(self.token2)
        )
        print("NON-MEMBER GET GROUP:", response.status_code, response.json())
        self.assertEqual(response.status_code, 404)
        self.assertIn('not found', response.json()['info'].lower())

        # 尝试邀请成员
        response = self.client.post(
            f'/api/chat/groups/{group.id}/members',
            data=json.dumps({'user_ids': [self.user3.id]}),
            content_type='application/json',
            **self._auth_header(self.token2)
        )
        print("NON-MEMBER INVITE:", response.status_code, response.json())
        self.assertEqual(response.status_code, 403)
        self.assertIn('not in this group', response.json()['info'].lower())