from django.contrib import admin
from .models import Friendship


@admin.register(Friendship)
class FriendshipAdmin(admin.ModelAdmin):

    # 列表页显示哪些字段
    list_display = (
        'id',
        'from_user',
        'to_user',
        'status',
        'created_at',
        'updated_at'
    )

    # 右侧筛选器
    list_filter = (
        'status',
        'created_at'
    )

    # 搜索框（支持跨表字段）
    search_fields = (
        'from_user__username',
        'to_user__username'
    )

    # 默认排序
    ordering = ('-created_at',)

    # 只读字段（防止人为修改时间）
    readonly_fields = ('created_at', 'updated_at')

    # 每页显示条数
    list_per_page = 20

    # 批量操作
    actions = ['mark_as_accepted', 'mark_as_rejected']

    def mark_as_accepted(self, request, queryset):
        queryset.update(status='accepted')
    mark_as_accepted.short_description = "标记为已接受"

    def mark_as_rejected(self, request, queryset):
        queryset.update(status='rejected')
    mark_as_rejected.short_description = "标记为已拒绝"

    # 禁止手动新增（推荐）
    def has_add_permission(self, request):
        return False