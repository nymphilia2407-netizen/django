from django.contrib import admin
from django.utils import timezone
from .models import Friendship

@admin.register(Friendship)
class FriendshipAdmin(admin.ModelAdmin):
    # 列表展示
    list_display=(
        'id',
        'relation',
        'from_user',
        'to_user',
        'status',
        'is_friend',
        'created_at',
        'updated_at'
    )
    # 查询优化
    list_select_related=('from_user','to_user')
    # 搜索 & 筛选
    search_fields=(
        'from_user__username',
        'to_user__username'
    )
    list_filter=(
        'status',
        'created_at'
    )
    ordering=('-created_at',)
    list_per_page=20

    # ========= 展示增强 =========
    def relation(self,obj):
        return f"{obj.from_user} → {obj.to_user}"
    relation.short_description="关系"
    def is_friend(self,obj):
        return obj.status=='accepted'
    is_friend.boolean=True
    is_friend.short_description="是否好友"

    # ========= 权限控制 =========
    def has_add_permission(self,request):
        return False
    def has_delete_permission(self,request,obj=None):
        return request.user.is_superuser
    def has_change_permission(self,request,obj=None):
        return request.user.is_superuser

    # ========= 只读字段 =========
    readonly_fields=(
        'from_user',
        'to_user',
        'created_at',
        'updated_at'
    )

    # ========= 数据校验 =========
    def save_model(self,request,obj,form,change):
        if obj.from_user==obj.to_user:
            raise ValueError("不能添加自己为好友")
        super().save_model(request,obj,form,change)

    # ========= 批量操作 =========
    actions=['mark_as_accepted','mark_as_rejected']
    @admin.action(description="标记为已接受")
    def mark_as_accepted(self,request,queryset):
        count=0
        for obj in queryset.filter(status='pending'):
            obj.status='accepted'
            obj.updated_at=timezone.now()
            obj.save()
            count+=1
        self.message_user(request,f"{count} 条请求已标记为已接受")
    @admin.action(description="标记为已拒绝")
    def mark_as_rejected(self,request,queryset):
        count=0
        for obj in queryset.filter(status='pending'):
            obj.status='rejected'
            obj.updated_at=timezone.now()
            obj.save()
            count+=1
        self.message_user(request,f"{count} 条请求已标记为已拒绝")