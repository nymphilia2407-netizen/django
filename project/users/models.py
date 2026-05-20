from django.contrib.auth.models import AbstractUser
from django.db import models

# Create your models here.

class User(AbstractUser):
    """
    自定义用户模型
    继承自 AbstractUser，获得了 Django 内置的用户名字段、密码管理等功能。
    未来可在这里添加额外字段，如 avatar, bio 等。
    """
    # 邮箱字段对于即时通讯很重要，设为唯一
    email = models.EmailField(unique=True, verbose_name='邮箱')
    avatar = models.TextField(blank=True, null=True, verbose_name='头像链接')

    birthday = models.DateField(null=True, blank=True, verbose_name='生日')
    address = models.CharField(max_length=255, blank=True, verbose_name='住址')
    signature = models.CharField(max_length=255, blank=True, verbose_name='个性签名')
    phone = models.CharField(max_length=20, blank=True, verbose_name='手机号')


    # USERNAME_FIELD 指定用于登录的字段
    USERNAME_FIELD = 'email'
    # REQUIRED_FIELDS 指定创建超级用户时必须填写的字段
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.username
