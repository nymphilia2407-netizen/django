import json
from django.test import TestCase, Client
from django.contrib.auth.hashers import check_password
from .models import User

class UserAuthAPITestCase(TestCase):
    def setUp(self):
        """初始化测试环境"""
        self.client = Client()
        # 所有 URL 末尾加上斜杠，以匹配路由定义
        self.register_url = '/api/auth/register/'
        self.login_url = '/api/auth/login/'
        self.logout_url = '/api/auth/logout/'
        self.profile_url = '/api/users/me/'
        self.search_url = '/api/users/search/'

        # 创建一个测试用户
        self.user_data = {
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'testpassword123'
        }
        User.objects.create_user(
            username='existinguser', 
            email='existing@example.com', 
            password='password'
        )

    def test_register_success(self):
        """测试用户成功注册"""
        response = self.client.post(
            self.register_url,
            data=json.dumps(self.user_data),
            content_type='application/json'
        )
        print("REGISTER:", response.status_code, response.content)
        self.assertEqual(response.status_code, 201) # API 文档要求返回 201
        resp_json = response.json()
        self.assertEqual(resp_json['code'], 0)
        self.assertTrue(User.objects.filter(email=self.user_data['email']).exists())
        user = User.objects.get(email=self.user_data['email'])
        self.assertTrue(check_password(self.user_data['password'], user.password))

    def test_register_duplicate_email(self):
        """测试使用已存在的邮箱注册"""
        self.user_data['email'] = 'existing@example.com'
        response = self.client.post(
            self.register_url,
            data=json.dumps(self.user_data),
            content_type='application/json'
        )
        print("REGISTER (duplicate):", response.status_code, response.content)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 1002)

    def test_login_success(self):
        """测试用户成功登录"""
        # 先注册一个用户
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        print("REGISTER (pre-login):", reg_resp.status_code, reg_resp.content)
        
        login_data = {
            'email': self.user_data['email'],
            'password': self.user_data['password']
        }
        response = self.client.post(
            self.login_url,
            data=json.dumps(login_data),
            content_type='application/json'
        )
        print("LOGIN:", response.status_code, response.content)
        self.assertEqual(response.status_code, 200)
        resp_json = response.json()
        self.assertEqual(resp_json['code'], 0)
        self.assertIn('token', resp_json['data'])
        self.assertEqual(resp_json['data']['username'], self.user_data['username'])

    def test_login_fail(self):
        """测试无效凭证登录"""
        login_data = {
            'email': 'existing@example.com',
            'password': 'wrongpassword'
        }
        response = self.client.post(
            self.login_url,
            data=json.dumps(login_data),
            content_type='application/json'
        )
        print("LOGIN (fail):", response.status_code, response.content)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['code'], 1003)

    def test_logout_success(self):
        """测试用户成功登出"""
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        print("REGISTER (pre-logout):", reg_resp.status_code, reg_resp.content)
        login_resp = self.client.post(self.login_url, data=json.dumps({'email': self.user_data['email'], 'password': self.user_data['password']}), content_type='application/json')
        print("LOGIN (pre-logout):", login_resp.status_code, login_resp.content)
        token = login_resp.json()['data']['token']

        response = self.client.post(
            self.logout_url,
            HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        print("LOGOUT:", response.status_code, response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['code'], 0)

    def test_get_user_profile_success(self):
        """测试成功获取用户信息"""
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        print("REGISTER (pre-get-profile):", reg_resp.status_code, reg_resp.content)
        login_resp = self.client.post(self.login_url, data=json.dumps({'email': self.user_data['email'], 'password': self.user_data['password']}), content_type='application/json')
        print("LOGIN (pre-get-profile):", login_resp.status_code, login_resp.content)
        token = login_resp.json()['data']['token']

        response = self.client.get(
            self.profile_url,
            HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        print("GET PROFILE:", response.status_code, response.content)
        self.assertEqual(response.status_code, 200)
        resp_json = response.json()
        self.assertEqual(resp_json['code'], 0)
        self.assertEqual(resp_json['data']['email'], self.user_data['email'])

    def test_get_user_profile_no_auth(self):
        """测试未授权获取用户信息"""
        response = self.client.get(self.profile_url)
        print("GET PROFILE (no auth):", response.status_code, response.content)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['code'], 2)

    def test_update_user_profile_success(self):
        """测试成功更新用户信息及密码"""
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        print("REGISTER (pre-update):", reg_resp.status_code, reg_resp.content)
        login_resp = self.client.post(self.login_url, data=json.dumps({'email': self.user_data['email'], 'password': self.user_data['password']}), content_type='application/json')
        print("LOGIN (pre-update):", login_resp.status_code, login_resp.content)
        token = login_resp.json()['data']['token']

        update_data = {
            'username': 'newtestuser',
            'avatar': 'http://example.com/new_avatar.jpg',
            'old_password': self.user_data['password'],
            'password': 'newpassword123'
        }
        response = self.client.put(
            self.profile_url,
            data=json.dumps(update_data),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        print("UPDATE PROFILE:", response.status_code, response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['code'], 0)

        # 验证数据库中的数据是否已更新
        user = User.objects.get(email=self.user_data['email'])
        self.assertEqual(user.username, update_data['username'])
        self.assertEqual(user.avatar, update_data['avatar'])
        self.assertTrue(check_password(update_data['password'], user.password))

    def test_update_email_with_current_password(self):
        """修改邮箱时携带 old_password 做身份校验，不要求同时提交新密码"""
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        self.assertEqual(reg_resp.status_code, 201)
        login_resp = self.client.post(
            self.login_url,
            data=json.dumps({'email': self.user_data['email'], 'password': self.user_data['password']}),
            content_type='application/json',
        )
        self.assertEqual(login_resp.status_code, 200)
        token = login_resp.json()['data']['token']

        new_mail = 'moved@example.com'
        response = self.client.put(
            self.profile_url,
            data=json.dumps(
                {
                    'email': new_mail,
                    'old_password': self.user_data['password'],
                }
            ),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['code'], 0)
        user = User.objects.get(username=self.user_data['username'])
        self.assertEqual(user.email, new_mail)

    def test_update_email_rejects_wrong_current_password(self):
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        self.assertEqual(reg_resp.status_code, 201)
        login_resp = self.client.post(
            self.login_url,
            data=json.dumps({'email': self.user_data['email'], 'password': self.user_data['password']}),
            content_type='application/json',
        )
        token = login_resp.json()['data']['token']

        response = self.client.put(
            self.profile_url,
            data=json.dumps(
                {
                    'email': 'other@example.com',
                    'old_password': 'wrong-password',
                }
            ),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 1004)

    def test_delete_user_account(self):
        """测试注销当前用户"""
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        print("REGISTER (pre-delete):", reg_resp.status_code, reg_resp.content)
        login_resp = self.client.post(self.login_url, data=json.dumps({'email': self.user_data['email'], 'password': self.user_data['password']}), content_type='application/json')
        print("LOGIN (pre-delete):", login_resp.status_code, login_resp.content)
        token = login_resp.json()['data']['token']

        response = self.client.delete(
            self.profile_url,
            HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        print("DELETE ACCOUNT:", response.status_code, response.content if response.content else b"<empty>")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(User.objects.filter(email=self.user_data['email']).exists())

    def test_search_users(self):
        """测试搜索用户"""
        reg_resp = self.client.post(self.register_url, data=json.dumps(self.user_data), content_type='application/json')
        print("REGISTER (pre-search):", reg_resp.status_code, reg_resp.content)
        login_resp = self.client.post(self.login_url, data=json.dumps({'email': self.user_data['email'], 'password': self.user_data['password']}), content_type='application/json')
        print("LOGIN (pre-search):", login_resp.status_code, login_resp.content)
        token = login_resp.json()['data']['token']

        response = self.client.get(
            f"{self.search_url}?q=existing",
            HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        print("SEARCH USERS:", response.status_code, response.content)
        self.assertEqual(response.status_code, 200)
        resp_json = response.json()
        self.assertEqual(resp_json['code'], 0)
        user_names = [user['username'] for user in resp_json['data']]
        self.assertIn('existinguser', user_names)