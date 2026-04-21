from django.contrib import admin
from django.db.models import Q
from .models import Friendship


@admin.register(Friendship)
class FriendshipAdmin(admin.ModelAdmin):

    # 列表展示
    list_display = (
        'id',
        'relation',        # 自定义展示
        'from_user',
        'to_user',
        'status',
        'is_friend',       # 可视化状态
        'created_at',
        'updated_at'
    )

    # 搜索 & 筛选
    search_fields = (
        'from_user__username',
        'to_user__username'
    )

    list_filter = (
        'status',
        'created_at'
    )

    ordering = ('-created_at',)

    list_per_page = 20

    # 性能优化
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related('from_user', 'to_user')

    # 可视化增强
    def relation(self, obj):
        return f"{obj.from_user} → {obj.to_user}"
    relation.short_description = "关系"

    def is_friend(self, obj):
        return obj.status == 'accepted'
    is_friend.boolean = True
    is_friend.short_description = "是否好友"

    # 权限控制

    # 禁止手动新增
    def has_add_permission(self, request):
        return False

    # 限制删除权限（仅超级管理员）
    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    # 控制是否允许修改
    def has_change_permission(self, request, obj=None):
        # 开发阶段可以改，生产建议关掉（GPT说的）
        return True

    # 只读字段（防止误操作）
    readonly_fields = (
        'from_user',
        'to_user',
        'created_at',
        'updated_at'
    )

    # 批量操作
    actions = ['mark_as_accepted', 'mark_as_rejected']

    def mark_as_accepted(self, request, queryset):
        queryset.update(status='accepted')
    mark_as_accepted.short_description = "标记为已接受"

    def mark_as_rejected(self, request, queryset):
        queryset.update(status='rejected')
    mark_as_rejected.short_description = "标记为已拒绝"