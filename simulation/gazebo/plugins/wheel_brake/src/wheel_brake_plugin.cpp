/**
 * @file wheel_brake_plugin.cpp
 * @brief Gazebo Classic model plugin — tekerlek freni (NC fren simulasyonu)
 *
 * PROBLEM: Gercek aracta NC (normalde kapali) fren donanimda tekerlegi tutar;
 * FSM /brake=true yayinlayinca fren AKTIF olur (kilitler). Ama Gazebo Classic'te
 * /brake mesajinin fiziksel karsiligi YOKTU -> %45 (24 deg) dik egimde arac
 * durunca yercekimi tekerlegi dondurup araci kaydiriyordu (saha gozlemi:
 * yukari rampada geri kayma, asagi rampada ileri kayma).
 *
 * COZUM: Bu plugin /brake (std_msgs/Bool) dinler. Fren AKTIF (true) iken her
 * fizik adiminda tekerlek joint'lerinin acisal hizini 0'a zorlar ve joint'i
 * o an bulundugu acida tutar (SetVelocity(0) + pozisyon kilidi). Boylece
 * yercekimi tekerlegi donduremez -> arac rampada SABIT kalir. Gercek NC
 * freninin sim karsiligi.
 *
 * SDF parametreleri:
 *   <brake_topic>   Fren komut topic'i (Bool)        [varsayilan: /brake/command]
 *   <joint>         Kilitlenecek joint (birden fazla) [varsayilan: yok -> hepsi]
 *   <default_engaged> Baslangicta fren durumu         [varsayilan: true]
 *                     (Teensy boot'ta fren AKTIF; FSM birakana kadar tutar.)
 */

#include <gazebo/gazebo.hh>
#include <gazebo/physics/physics.hh>
#include <gazebo/common/common.hh>
#include <gazebo_ros/node.hpp>
#include <rclcpp/rclcpp.hpp>
#include <std_msgs/msg/bool.hpp>

#include <string>
#include <vector>

namespace gazebo
{
  class WheelBrakePlugin : public ModelPlugin
  {
  public:
    void Load(physics::ModelPtr model, sdf::ElementPtr sdf) override
    {
      model_ = model;

      // ── SDF: fren topic'i ──
      brake_topic_ = sdf->Get<std::string>("brake_topic", "/brake/command").first;

      // ── SDF: default fren durumu (Teensy boot'ta fren AKTIF, fail-safe) ──
      engaged_ = sdf->Get<bool>("default_engaged", true).first;

      // ── SDF: kilitlenecek joint'ler. Verilmezse TUM tekerlek joint'leri
      //    (continuous/revolute) otomatik toplanir. ──
      if (sdf->HasElement("joint"))
      {
        sdf::ElementPtr je = sdf->GetElement("joint");
        while (je)
        {
          std::string jn = je->Get<std::string>();
          physics::JointPtr j = model_->GetJoint(jn);
          if (j)
            joints_.push_back(j);
          else
            gzerr << "[WheelBrake] joint bulunamadi: " << jn << "\n";
          je = je->GetNextElement("joint");
        }
      }
      else
      {
        // Otomatik: model'in tum donen (continuous/revolute) joint'leri.
        for (auto &j : model_->GetJoints())
        {
          if (j->GetType() & physics::Joint::HINGE_JOINT)
            joints_.push_back(j);
        }
      }

      if (joints_.empty())
      {
        gzerr << "[WheelBrake] kilitlenecek joint YOK — plugin atil\n";
        return;
      }
      hold_pos_.assign(joints_.size(), 0.0);   // joint basi kilit acisi

      // ── ROS node (gazebo_ros) + /brake abonesi ──
      ros_node_ = gazebo_ros::Node::Get(sdf);
      brake_sub_ = ros_node_->create_subscription<std_msgs::msg::Bool>(
          brake_topic_, rclcpp::QoS(10),
          [this](const std_msgs::msg::Bool::SharedPtr msg)
          {
            engaged_ = msg->data;
          });

      gzmsg << "[WheelBrake] hazir: topic=" << brake_topic_
            << ", joint sayisi=" << joints_.size()
            << ", baslangic fren=" << (engaged_ ? "AKTIF" : "cozuk") << "\n";

      // ── Her fizik adiminda fren uygula ──
      update_connection_ = event::Events::ConnectWorldUpdateBegin(
          std::bind(&WheelBrakePlugin::OnUpdate, this));
    }

  private:
    void OnUpdate()
    {
      if (!engaged_)
      {
        // Fren cozuk: joint'e karisma; diff_drive/serbest donme normal.
        // Kilit acildi bayragini sifirla (bir sonraki fren'de tazele).
        locked_ = false;
        return;
      }

      // Fren AKTIF: tekerlekleri o an bulunduklari acida TUT.
      // Ilk kilit aninda mevcut acilari yakala; her adimda o acilara zorla +
      // hizi sifirla. Boylece yercekimi tekerlegi donduremez.
      for (size_t i = 0; i < joints_.size(); ++i)
      {
        physics::JointPtr j = joints_[i];
        if (!locked_)
          hold_pos_[i] = j->Position(0);
        // Hizi sifira zorla (patinaj/kayma momentumunu kes).
        j->SetVelocity(0, 0.0);
        // Pozisyonu kilit acisinda tut (yercekimi kaydirmasin).
        j->SetPosition(0, hold_pos_[i]);
      }
      locked_ = true;
    }

    physics::ModelPtr model_;
    std::vector<physics::JointPtr> joints_;
    std::vector<double> hold_pos_;            // joint basi kilit acisi (Load'da boyutlandirilir)
    std::string brake_topic_;
    bool engaged_{true};
    bool locked_{false};

    gazebo_ros::Node::SharedPtr ros_node_;
    rclcpp::Subscription<std_msgs::msg::Bool>::SharedPtr brake_sub_;
    event::ConnectionPtr update_connection_;
  };

  GZ_REGISTER_MODEL_PLUGIN(WheelBrakePlugin)
}  // namespace gazebo
